import json
import re
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree import ElementTree

from pydantic import ValidationError

from common.dto import ApiResultDTO, AmountStatus, CostDTO, ErrorDTO
from common.enums import ErrorCode


ERROR_MESSAGES = {
    ErrorCode.AUTH_ERROR: "공급원 인증 또는 서비스 권한을 확인해 주세요.",
    ErrorCode.INVALID_REQUEST: "공급원 조회 조건을 확인해 주세요.",
    ErrorCode.UNSUPPORTED_MODE: "이 공급원에서 지원하지 않는 조회 조건이에요.",
    ErrorCode.RATE_LIMITED: "공급원 호출 한도에 도달했어요.",
    ErrorCode.UPSTREAM_TIMEOUT: "공급원 응답 시간이 초과됐어요.",
    ErrorCode.UPSTREAM_ERROR: "공급원 연결 또는 처리 중 오류가 발생했어요.",
    ErrorCode.INVALID_RESPONSE: "공급원의 응답 형식을 확인할 수 없어요.",
    ErrorCode.AMBIGUOUS_EMPTY: "공급원의 빈 응답 원인을 확인할 수 없어요.",
}


class AdapterFailure(Exception):
    def __init__(self, code, *, upstream_code=None, http_status=None, retryable=False, message=None):
        super().__init__(message or ERROR_MESSAGES[code])
        self.error = ErrorDTO(code=code, message=str(self), upstream_code=upstream_code,
                              http_status=http_status, retryable=retryable)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class JsonClient:
    def __init__(self, *, timeout=8, opener=None):
        self.timeout = timeout
        self.opener = opener if opener is not None else build_opener(NoRedirect)

    def request(self, url, *, params, headers=None, body=None):
        query = urlencode(params)
        request_headers = {"Accept": "application/json", **(headers or {})}
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            request_headers["Content-Type"] = "application/json; charset=utf-8"
        request = Request(f"{url}?{query}" if query else url, data=data, headers=request_headers)
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                raw = response.read(2 * 1024 * 1024 + 1)
        except HTTPError as exc:
            exc.close()
            code = {
                400: ErrorCode.INVALID_REQUEST, 401: ErrorCode.AUTH_ERROR, 403: ErrorCode.AUTH_ERROR,
                408: ErrorCode.UPSTREAM_TIMEOUT, 429: ErrorCode.RATE_LIMITED, 504: ErrorCode.UPSTREAM_TIMEOUT,
            }.get(exc.code, ErrorCode.UPSTREAM_ERROR)
            raise AdapterFailure(code, http_status=exc.code,
                                 retryable=exc.code in {408, 429} or 500 <= exc.code <= 599) from None
        except (URLError, OSError) as exc:
            timed_out = isinstance(exc, TimeoutError) or isinstance(getattr(exc, "reason", None), TimeoutError)
            code = ErrorCode.UPSTREAM_TIMEOUT if timed_out else ErrorCode.UPSTREAM_ERROR
            raise AdapterFailure(code, retryable=True) from None
        if len(raw) > 2 * 1024 * 1024:
            raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
        try:
            payload = json.loads(raw)
        except (ValueError, UnicodeError):
            if url.startswith("https://apis.data.go.kr/"):
                self.raise_tago_xml_error(raw)
            raise AdapterFailure(ErrorCode.INVALID_RESPONSE) from None
        if not isinstance(payload, dict):
            raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
        return payload

    @staticmethod
    def raise_tago_xml_error(raw):
        if not raw.lstrip().startswith(b"<") or b"<!" in raw:
            return
        try:
            root = ElementTree.fromstring(raw)
        except ElementTree.ParseError:
            return
        code = root.findtext(".//returnReasonCode") or root.findtext(".//resultCode")
        if code is not None and code not in {"0", "00"}:
            tago_error(code)


def tago_error(code):
    code = str(code).strip()
    if re.fullmatch(r"[0-9]{1,2}", code) is None:
        raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
    if int(code) in {20, 21, 30, 31, 32, 33}:
        category = ErrorCode.AUTH_ERROR
    elif int(code) in {10, 11, 12, 14}:
        category = ErrorCode.INVALID_REQUEST
    elif int(code) == 22:
        category = ErrorCode.RATE_LIMITED
    elif int(code) == 5:
        category = ErrorCode.UPSTREAM_TIMEOUT
    else:
        category = ErrorCode.UPSTREAM_ERROR
    raise AdapterFailure(category, upstream_code=code, retryable=category in {
        ErrorCode.RATE_LIMITED, ErrorCode.UPSTREAM_TIMEOUT, ErrorCode.UPSTREAM_ERROR,
    })


class DomesticAdapter:
    provider: str

    def __init__(self, key, *, client=None):
        self.key = (key or "").strip()
        self.client = client if client is not None else JsonClient()

    def fetch(self, query):
        return self.result(self.fetch_data, query)

    def result(self, operation, query):
        now = datetime.now(UTC)
        try:
            if not self.key:
                raise AdapterFailure(ErrorCode.AUTH_ERROR)
            data, warnings = operation(query, now)
            return ApiResultDTO(ok=True, provider=self.provider, data=data, warnings=warnings, fetched_at=now)
        except AdapterFailure as exc:
            error = exc.error
        except (ValidationError, KeyError, TypeError, ValueError, OverflowError, AttributeError):
            error = ErrorDTO(code=ErrorCode.INVALID_RESPONSE, message=ERROR_MESSAGES[ErrorCode.INVALID_RESPONSE])
        return ApiResultDTO(ok=False, provider=self.provider, error=error, fetched_at=now)


def nonnegative(value):
    if value is None or value == "":
        return None
    try:
        number = Decimal(str(value))
    except InvalidOperation as exc:
        raise AdapterFailure(ErrorCode.INVALID_RESPONSE) from exc
    if not number.is_finite() or number < 0:
        raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
    return number


def whole_number(value):
    number = nonnegative(value)
    if number is None:
        raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
    if number != number.to_integral_value() or number > 2**63 - 1:
        raise AdapterFailure(ErrorCode.INVALID_RESPONSE)
    return int(number)


def krw_cost(amount, cost_type, cost_basis, source, *, amount_status, price_kind):
    return CostDTO(amount=amount, currency_code="KRW", cost_type=cost_type, cost_basis=cost_basis,
                   source=source, amount_status=AmountStatus.UNKNOWN if amount is None else amount_status,
                   price_kind=price_kind)


def option_id(provider, *parts):
    return f"{provider}:{sha256(repr(parts).encode()).hexdigest()[:32]}"
