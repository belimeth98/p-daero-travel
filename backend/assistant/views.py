from django.db.models import Q
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from rest_framework.generics import GenericAPIView, ListCreateAPIView, RetrieveUpdateAPIView

from .models import ChatSession
from .serializers import ChatSessionSerializer


class PrivateChatView(GenericAPIView):
    def finalize_response(self, *args, **kwargs):
        response = super().finalize_response(*args, **kwargs)
        add_never_cache_headers(response)
        return response

    def sessions(self):
        return ChatSession.objects.filter(user=self.request.user).filter(
            Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now()),
        )


class ChatSessionListView(PrivateChatView, ListCreateAPIView):
    serializer_class = ChatSessionSerializer

    def get_queryset(self):
        return self.sessions()

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class ChatSessionDetailView(PrivateChatView, RetrieveUpdateAPIView):
    serializer_class = ChatSessionSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        return self.sessions()
