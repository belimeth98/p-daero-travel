from datetime import timedelta
from unittest.mock import Mock, patch

from django.conf import settings
from django.test import SimpleTestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from assistant.models import ChatMessage, ChatSession
from common.enums import ErrorCode
from integrations.adapters.domestic.common import AdapterFailure
from integrations.adapters.shared.chat import ChatProviderNotConfigured, GmsResponsesAdapter

from .test_trips import TripApiTestCase


def completion(content, **extra):
    return {"status": "completed", "output": [
        {"type": "reasoning", "summary": []},
        {"type": "message", "status": "completed", "role": "assistant",
         "content": [{"type": "output_text", "text": content}], **extra},
    ]}


class ChatAdapterTests(SimpleTestCase):
    def test_configured_gms_uses_selected_model_and_explicit_text_response(self):
        http = Mock()
        http.request.return_value = completion("안내입니다.")
        history = [{"role": "user", "content": "질문"}]
        base = "https://gms.ssafy.io/gmsapi/api.openai.com/v1"
        for url in (f"{base}/", f"{base}/responses"):
            with self.subTest(url=url):
                adapter = GmsResponsesAdapter.from_environment({
                    "GMS_BASE_URL": url, "GMS_MODEL": "synthetic-model", "GMS_API_KEY": "synthetic-key",
                }, client=http)
                self.assertEqual(adapter.reply(history), "안내입니다.")
                http.request.assert_called_with(
                    f"{base}/responses", params={}, headers={"Authorization": "Bearer synthetic-key"},
                    body={"model": "synthetic-model", "input": history, "store": False, "max_output_tokens": 1200},
                )

    def test_rejects_missing_config_and_never_forwards_gms_key_to_another_host(self):
        http = Mock()
        for url in ("", "http://gms.ssafy.io", "https://example.test", "https://gms.ssafy.io@another.test",
                    "https://gms.ssafy.io:8443", "https://gms.ssafy.io.evil.test"):
            with self.subTest(url=url), self.assertRaises(ChatProviderNotConfigured):
                GmsResponsesAdapter.from_environment({
                    "GMS_BASE_URL": url, "GMS_MODEL": "synthetic", "GMS_API_KEY": "synthetic-key",
                }, client=http)
        http.request.assert_not_called()

    def test_maps_malformed_and_tool_responses_to_invalid_response(self):
        http = Mock()
        adapter = GmsResponsesAdapter("https://example.test/v1/responses", "synthetic", "synthetic", client=http)
        for bad in ({}, completion(None), completion("확인", type="function_call"),
                    {**completion("확인"), "status": "incomplete"}, completion("x" * 8001)):
            with self.subTest(shape=type(bad)), self.assertRaises(AdapterFailure) as error:
                http.request.return_value = bad
                adapter.reply([])
            self.assertEqual(error.exception.error.code, ErrorCode.INVALID_RESPONSE)


class ChatMessageTests(TripApiTestCase):
    def setUp(self):
        super().setUp()
        self.session = ChatSession.objects.create(user=self.user)
        self.url = reverse("ai-session-messages", args=[self.session.pk])
        self.provider = Mock()
        self.provider.reply.return_value = "출발지를 알려 주세요."

    def post(self, content):
        return self.client.post(self.url, {"content": content}, format="json")

    def test_reply_pair_retrieval_context_order_and_travel_scope(self):
        trip = self.create_trip(title="외부로 전달하지 않을 제목", duration_days=2, party_size=3)
        self.session.trip_id = trip["id"]
        self.session.save(update_fields=["trip"])
        with patch("assistant.chat.GmsResponsesAdapter.from_environment", return_value=self.provider):
            first = self.post("교통편이 궁금해요.")
            second = self.post("서울에서 출발해요.")
        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(second.status_code, 201, second.data)
        self.assertEqual((first.data["user_message"]["sequence"], first.data["assistant_message"]["sequence"]), (1, 2))
        self.assertEqual(second.data["assistant_message"]["sequence"], 4)
        history = self.provider.reply.call_args.args[0]
        self.assertIn("2일, 인원은 3명", history[0]["content"])
        self.assertNotIn("외부로 전달하지 않을 제목", str(history))
        self.assertEqual([entry["role"] for entry in history], ["system", "user", "assistant", "user"])
        data = self.client.get(self.url, {"page_size": 2, "page": 2})
        self.assertEqual(data.data["count"], 4)
        self.assertEqual([row["sequence"] for row in data.data["results"]], [3, 4])
        self.assertIn("no-store", data["Cache-Control"])
        self.assertEqual(self.client.get(self.trip_url(trip)).data["plan_version"], 1)

    def test_redacts_credentials_and_reservation_codes_before_sending_or_saving(self):
        self.provider.reply.return_value = "예약번호: BOOK12345"
        with patch.dict("os.environ", {"TEST_API_KEY": "confirmed-local-key"}), patch(
            "assistant.chat.GmsResponsesAdapter.from_environment", return_value=self.provider,
        ):
            response = self.post("confirmed-local-key bearer synthetic-secret-token 예약번호 AB123C")
        self.assertEqual(response.status_code, 201, response.data)
        provider_context = str(self.provider.reply.call_args.args)
        history = " ".join(self.session.messages.values_list("content", flat=True))
        for secret in ("confirmed-local-key", "synthetic-secret-token", "AB123C", "BOOK12345"):
            self.assertNotIn(secret, provider_context)
            self.assertNotIn(secret, history)
        self.assertIn("[가림]", history)

    def test_redacts_pasted_json_and_environment_credentials(self):
        self.provider.reply.return_value = '{"api_key":"synthetic-returned-value"}'
        with patch("assistant.chat.GmsResponsesAdapter.from_environment", return_value=self.provider):
            response = self.post('{"api_key":"synthetic-quoted-value"}\nGMS_API_KEY=synthetic-pasted-value')
        self.assertEqual(response.status_code, 201, response.data)
        outbound = str(self.provider.reply.call_args.args)
        stored = " ".join(self.session.messages.values_list("content", flat=True))
        for secret in ("synthetic-quoted-value", "synthetic-pasted-value", "synthetic-returned-value"):
            self.assertNotIn(secret, outbound)
            self.assertNotIn(secret, stored)

    def test_owner_expiry_validation_and_csrf_gate_before_provider_call(self):
        other = ChatSession.objects.create(user=self.other)
        expired = ChatSession.objects.create(user=self.user, expires_at=timezone.now() - timedelta(seconds=1))
        with patch("assistant.chat.GmsResponsesAdapter.from_environment", return_value=self.provider) as adapter:
            self.assertEqual(self.post("  ").status_code, 400)
            self.assertEqual(self.client.post(self.url, {"content": "질문", "role": "system"},
                                              format="json").status_code, 400)
            for session in (other, expired):
                url = reverse("ai-session-messages", args=[session.pk])
                self.assertEqual(self.client.get(url).status_code, 404)
                self.assertEqual(self.client.post(url, {"content": "질문"}, format="json").status_code, 404)
            browser = APIClient(enforce_csrf_checks=True)
            self.assertEqual(browser.get(self.url).status_code, 401)
            browser.force_login(self.user)
            self.assertEqual(browser.post(self.url, {"content": "질문"}, format="json").status_code, 403)
            adapter.assert_not_called()
            token = browser.get(reverse("accounts:csrf")).cookies[settings.CSRF_COOKIE_NAME].value
            response = browser.post(self.url, {"content": "질문"}, format="json", HTTP_X_CSRFTOKEN=token)
            self.assertEqual(response.status_code, 201, response.data)

    def test_provider_errors_do_not_store_partial_turn_or_update_session(self):
        before = self.session.updated_at
        with patch("assistant.chat.GmsResponsesAdapter.from_environment", side_effect=ChatProviderNotConfigured):
            self.assertEqual(self.post("질문").status_code, 503)
        with patch("assistant.chat.GmsResponsesAdapter.from_environment", return_value=self.provider):
            for upstream, http in ((ErrorCode.RATE_LIMITED, 503), (ErrorCode.UPSTREAM_TIMEOUT, 504),
                                   (ErrorCode.INVALID_RESPONSE, 502)):
                with self.subTest(upstream=upstream):
                    self.provider.reply.side_effect = AdapterFailure(upstream)
                    self.assertEqual(self.post("질문").status_code, http)
        self.session.refresh_from_db()
        self.assertEqual(self.session.updated_at, before)
        self.assertFalse(self.session.messages.exists())

    def test_gms_timeout_preserves_previous_turn_and_excludes_upstream_detail(self):
        with patch("assistant.chat.GmsResponsesAdapter.from_environment", return_value=self.provider):
            self.assertEqual(self.post("첫 질문").status_code, 201)
            previous = list(self.session.messages.values())
            self.provider.reply.side_effect = AdapterFailure(ErrorCode.UPSTREAM_TIMEOUT, message="synthetic-gms-detail")
            with self.assertLogs("django.request", level="ERROR") as logs:
                response = self.post("두 번째 질문")
        self.assertEqual(response.status_code, 504)
        self.assertEqual(list(self.session.messages.values()), previous)
        self.assertNotIn("synthetic-gms-detail", response.content.decode())
        self.assertNotIn("synthetic-gms-detail", "\n".join(logs.output))

    def test_concurrent_history_change_returns_conflict_and_keeps_winning_turn(self):
        def concurrent_reply(history):
            ChatMessage.objects.bulk_create([
                ChatMessage(session=self.session, role="USER", content="먼저 저장된 질문", sequence=1),
                ChatMessage(session=self.session, role="ASSISTANT", content="먼저 저장된 답변", sequence=2),
            ])
            return "겹친 답변"

        self.provider.reply.side_effect = concurrent_reply
        with patch("assistant.chat.GmsResponsesAdapter.from_environment", return_value=self.provider):
            response = self.post("겹친 질문")
        self.assertEqual(response.status_code, 409, response.data)
        self.assertEqual(list(self.session.messages.values_list("sequence", flat=True)), [1, 2])
