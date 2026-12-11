from rest_framework.authentication import CSRFCheck, SessionAuthentication
from rest_framework.exceptions import PermissionDenied


class CsrfRejected(PermissionDenied):
    default_code = "csrf_failed"


class ApiSessionAuthentication(SessionAuthentication):
    def enforce_csrf(self, request):
        check = CSRFCheck(lambda request: None)
        check.process_request(request)
        if check.process_view(request, None, (), {}):
            raise CsrfRejected()
