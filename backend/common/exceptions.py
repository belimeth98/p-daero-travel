from uuid import uuid4

from django.http import JsonResponse
from django.views import defaults, csrf
from rest_framework.exceptions import AuthenticationFailed, NotAuthenticated, ValidationError
from rest_framework.views import exception_handler

from .authentication import CsrfRejected

ERRORS = {
    400: ("VALIDATION_ERROR", "입력을 확인해 주세요."),
    401: ("AUTHENTICATION_REQUIRED", "인증 정보를 확인해 주세요."),
    403: ("PERMISSION_DENIED", "이 작업을 수행할 권한이 없습니다."),
    404: ("NOT_FOUND", "요청한 정보를 찾을 수 없습니다."),
    405: ("METHOD_NOT_ALLOWED", "지원하지 않는 요청 방식입니다."),
    406: ("NOT_ACCEPTABLE", "지원하지 않는 응답 형식입니다."),
    409: ("CONFLICT", "요청이 현재 상태와 충돌합니다."),
    415: ("UNSUPPORTED_MEDIA_TYPE", "지원하지 않는 요청 형식입니다."),
    429: ("RATE_LIMITED", "잠시 후 다시 시도해 주세요."),
    500: ("INTERNAL_ERROR", "서버에서 오류가 발생했습니다."),
    502: ("UPSTREAM_ERROR", "외부 서비스 응답을 처리하지 못했습니다."),
    503: ("SERVICE_UNAVAILABLE", "서비스를 일시적으로 사용할 수 없습니다."),
    504: ("UPSTREAM_TIMEOUT", "외부 서비스 응답이 지연되고 있습니다."),
}
CSRF_ERROR = ("CSRF_FAILED", "CSRF 토큰을 확인해 주세요.")


def error_payload(status, *, error=None, fields=None):
    code, message = error or ERRORS.get(status, ERRORS[500])
    return {
        "error": {
            "code": code,
            "message": message,
            "fields": fields or {},
            "retryable": status in {429, 502, 503, 504},
        },
        "request_id": uuid4().hex,
    }


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None

    if isinstance(exc, (NotAuthenticated, AuthenticationFailed)):
        response.status_code = 401
    error = CSRF_ERROR if isinstance(exc, CsrfRejected) else getattr(exc, "api_error", None)
    fields = None
    if isinstance(exc, ValidationError):
        fields = exc.detail if isinstance(exc.detail, dict) else {"non_field_errors": exc.detail}
    response.data = error_payload(response.status_code, error=error, fields=fields)
    return response


def csrf_failure(request, reason=""):
    if request.path_info.startswith("/api/v1/"):
        return JsonResponse(error_payload(403, error=CSRF_ERROR), status=403)
    return csrf.csrf_failure(request, reason=reason)


def not_found(request, exception):
    if request.path_info.startswith("/api/v1/"):
        return JsonResponse(error_payload(404), status=404)
    return defaults.page_not_found(request, exception)


def server_error(request):
    if request.path_info.startswith("/api/v1/"):
        return JsonResponse(error_payload(500), status=500)
    return defaults.server_error(request)
