import os
from urllib.parse import urlsplit

from common.enums import ErrorCode

from ..domestic.common import AdapterFailure, JsonClient


class ChatProviderNotConfigured(Exception):
    pass


class ChatCompletionAdapter:
    """Plain-text messages for a configured Chat Completions endpoint."""

    def __init__(self, endpoint, model, key, *, client=None):
        self.endpoint = endpoint
        self.model = model
        self.key = key
        self.client = client if client is not None else JsonClient(timeout=20)

    @classmethod
    def from_environment(cls, env=None, *, client=None):
        env = os.environ if env is None else env
        base = (env.get("LLM_BASE_URL") or "").strip().rstrip("/")
        model = (env.get("LLM_MODEL") or "").strip()
        try:
            parts = urlsplit(base)
            port = parts.port
        except ValueError:
            raise ChatProviderNotConfigured() from None
        if (parts.scheme != "https" or not parts.hostname or parts.username is not None
                or parts.query or parts.fragment or not model or any(char.isspace() for char in base)):
            raise ChatProviderNotConfigured()
        key = (env.get("LLM_API_KEY") or "").strip()
        if not key and parts.hostname == "gms.ssafy.io" and port in {None, 443}:
            key = (env.get("GMS_API_KEY") or "").strip()
        if not key:
            raise ChatProviderNotConfigured()
        path = parts.path if parts.path.endswith("/chat/completions") else f"{parts.path}/chat/completions"
        endpoint = parts._replace(path=path).geturl()
        return cls(endpoint, model, key, client=client)

    def reply(self, messages):
        payload = self.client.request(
            self.endpoint, params={}, headers={"Authorization": f"Bearer {self.key}"},
            body={"model": self.model, "messages": messages, "store": False},
        )
        try:
            choice = payload["choices"][0]
            message = choice["message"]
            content = message["content"]
            if (message.get("role") != "assistant" or message.get("tool_calls") or message.get("function_call")
                    or choice.get("finish_reason") in {"content_filter", "tool_calls", "function_call"}
                    or not isinstance(content, str) or not content.strip() or len(content) > 8000):
                raise ValueError
        except (AttributeError, IndexError, KeyError, TypeError, ValueError):
            raise AdapterFailure(ErrorCode.INVALID_RESPONSE) from None
        return content.strip()
