import os
from urllib.parse import urlsplit

from common.enums import ErrorCode

from ..domestic.common import AdapterFailure, JsonClient


class ChatProviderNotConfigured(Exception):
    pass


class GmsResponsesAdapter:
    """Plain-text messages through the SSAFY GMS Responses endpoint."""

    def __init__(self, endpoint, model, key, *, client=None):
        self.endpoint = endpoint
        self.model = model
        self.key = key
        self.client = client if client is not None else JsonClient(timeout=45)

    @classmethod
    def from_environment(cls, env=None, *, client=None):
        env = os.environ if env is None else env
        base = (env.get("GMS_BASE_URL") or "").strip().rstrip("/")
        model = (env.get("GMS_MODEL") or "").strip()
        key = (env.get("GMS_API_KEY") or "").strip()
        try:
            parts = urlsplit(base)
            port = parts.port
        except ValueError:
            raise ChatProviderNotConfigured() from None
        if (parts.scheme != "https" or parts.hostname != "gms.ssafy.io" or port not in {None, 443}
                or parts.username is not None or parts.query or parts.fragment
                or parts.path not in {"/gmsapi/api.openai.com/v1", "/gmsapi/api.openai.com/v1/responses"}
                or not model or not key or any(char.isspace() for char in base)):
            raise ChatProviderNotConfigured()
        path = parts.path if parts.path.endswith("/responses") else f"{parts.path}/responses"
        endpoint = parts._replace(path=path).geturl()
        return cls(endpoint, model, key, client=client)

    def reply(self, messages, *, json_output=False, max_output_tokens=1200):
        body = {"model": self.model, "input": messages, "store": False, "max_output_tokens": max_output_tokens}
        if json_output:
            body["text"] = {"format": {"type": "json_object"}}
        payload = self.client.request(
            self.endpoint, params={}, headers={"Authorization": f"Bearer {self.key}"},
            body=body,
        )
        try:
            if payload["status"] != "completed" or payload.get("error") or not isinstance(payload["output"], list):
                raise ValueError
            texts = []
            for item in payload["output"]:
                if item["type"] == "reasoning":
                    continue
                if item["type"] != "message" or item["role"] != "assistant" or item["status"] != "completed":
                    raise ValueError
                for part in item["content"]:
                    if part["type"] != "output_text" or not isinstance(part["text"], str):
                        raise ValueError
                    texts.append(part["text"])
            content = "\n".join(texts).strip()
            if not content or len(content) > 8000:
                raise ValueError
        except (AttributeError, KeyError, TypeError, ValueError):
            raise AdapterFailure(ErrorCode.INVALID_RESPONSE) from None
        return content
