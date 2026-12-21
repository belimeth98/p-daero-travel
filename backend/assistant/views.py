from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from rest_framework import status
from rest_framework.generics import GenericAPIView, ListCreateAPIView, RetrieveUpdateAPIView
from rest_framework.response import Response

from trips.models import Trip

from .chat import prepare_turn, save_turn
from .models import ChatSession
from .serializers import ChatInputSerializer, ChatMessageSerializer, ChatSessionSerializer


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
        queryset = self.sessions()
        trip = self.request.query_params.get("trip")
        if trip is not None:
            # The trip filter is only valid for the caller's own trips; others look like a missing trip.
            if not trip.isdigit() or not Trip.objects.filter(pk=int(trip), user=self.request.user).exists():
                raise Http404
            queryset = queryset.filter(trip_id=int(trip))
        return queryset

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class ChatSessionDetailView(PrivateChatView, RetrieveUpdateAPIView):
    serializer_class = ChatSessionSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        return self.sessions()


class ChatMessageView(PrivateChatView):
    serializer_class = ChatMessageSerializer

    def get_session(self, pk):
        return get_object_or_404(self.sessions().select_related("trip"), pk=pk)

    def get(self, request, pk):
        session = self.get_session(pk)
        messages = self.paginate_queryset(session.messages.all())
        return self.get_paginated_response(self.get_serializer(messages, many=True).data)

    def post(self, request, pk):
        session = self.get_session(pk)
        serializer = ChatInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        content = serializer.validated_data["content"]
        last_sequence, reply = prepare_turn(session, content)
        user_message, assistant_message = save_turn(self.sessions(), session, last_sequence, content, reply)
        return Response({
            "user_message": self.get_serializer(user_message).data,
            "assistant_message": self.get_serializer(assistant_message).data,
        }, status=status.HTTP_201_CREATED)
