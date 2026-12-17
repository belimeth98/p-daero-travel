import os
import re

from django.db import transaction
from django.http import Http404
from django.utils import timezone
from rest_framework.exceptions import APIException

from common.enums import ErrorCode
from integrations.adapters.domestic.common import AdapterFailure
from integrations.adapters.shared.chat import ChatProviderNotConfigured, GmsResponsesAdapter

from .models import ChatMessage


HISTORY_MESSAGE_LIMIT = 6
SYSTEM_MESSAGE = (
    "여행 계획을 돕는 P대로의 어시스턴트입니다. 한국어로 답하고, 확인되지 않은 가격·운행·영업 정보를 "
    "확정해 안내하지 마세요. 추가 조건이 필요하면 질문하고, 예약이나 일정 변경을 반영했다고 말하지 마세요."
)
LABELED_PRIVATE_VALUE = re.compile(
    r"(\b(?:api[ _-]?key|access[ _-]?token|booking[ _-]?(?:code|number|reference)|authorization)\b"
    r"|\b(?:[A-Z0-9]+_)+(?:API_KEY|APP_KEY|SECRET_KEY|JS_KEY|GO_KR_KEY)\b"
    r"|예약[ \t]*(?:번호|코드)|인증[ \t]*토큰)"
    r"""(["']?[ \t]*[:=：]?[ \t]*["']?)(?:bearer[ \t]+)?[A-Za-z0-9_+./=%-]{5,}""",
    re.IGNORECASE,
)
PRIVATE_KEY_VALUE = re.compile(r"\b(?:sk-[A-Za-z0-9_-]{12,}|bearer\s+[A-Za-z0-9._~+/=-]{12,})", re.IGNORECASE)


def redact_private_text(text):
    for name, value in os.environ.items():
        if name.endswith(("_API_KEY", "_APP_KEY", "_SECRET_KEY", "_JS_KEY", "_GO_KR_KEY")) and len(value) >= 8:
            text = text.replace(value, "[가림]")
    text = LABELED_PRIVATE_VALUE.sub(r"\1\2[가림]", text)
    return PRIVATE_KEY_VALUE.sub("[가림]", text).strip()


class ChatUnavailable(APIException):
    status_code = 503


class ChatChanged(APIException):
    status_code = 409


def request_reply(history, **options):
    try:
        return redact_private_text(GmsResponsesAdapter.from_environment().reply(history, **options))
    except ChatProviderNotConfigured:
        raise ChatUnavailable() from None
    except AdapterFailure as exc:
        code = exc.error.code
        if code in {ErrorCode.AUTH_ERROR, ErrorCode.RATE_LIMITED}:
            raise ChatUnavailable() from None
        error = APIException()
        error.status_code = 504 if code == ErrorCode.UPSTREAM_TIMEOUT else 502
        raise error from None


def prepare_turn(session, content):
    prior = list(session.messages.order_by("-sequence").only("role", "content", "sequence")[:HISTORY_MESSAGE_LIMIT])
    system = SYSTEM_MESSAGE
    trip = session.trip
    if trip is not None and trip.user_id == session.user_id:
        system = f"{system}\n연결된 여행의 계획 기간은 {trip.duration_days}일, 인원은 {trip.party_size}명입니다."
    history = [{"role": "system", "content": system}]
    history.extend({"role": row.role.lower(), "content": redact_private_text(row.content)} for row in reversed(prior))
    history.append({"role": "user", "content": content})
    return (prior[0].sequence if prior else 0), request_reply(history)


@transaction.atomic
def save_turn(sessions, session, last_sequence, content, reply):
    # Update before reading inside the transaction so SQLite serializes concurrent writers.
    if not sessions.filter(pk=session.pk, trip_id=session.trip_id).update(updated_at=timezone.now()):
        if sessions.filter(pk=session.pk).exists():
            raise ChatChanged()
        raise Http404
    latest = session.messages.order_by("-sequence").values_list("sequence", flat=True).first() or 0
    if latest != last_sequence:
        raise ChatChanged()
    return ChatMessage.objects.bulk_create([
        ChatMessage(session=session, role=ChatMessage.Role.USER, content=content, sequence=latest + 1),
        ChatMessage(session=session, role=ChatMessage.Role.ASSISTANT, content=reply, sequence=latest + 2),
    ])
