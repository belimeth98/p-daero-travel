from rest_framework import serializers

from trips.models import Trip

from .chat import redact_private_text
from .models import ChatMessage, ChatSession


class ChatSessionSerializer(serializers.ModelSerializer):
    title = serializers.CharField(max_length=150, allow_null=True, required=False)
    trip_id = serializers.PrimaryKeyRelatedField(
        source="trip", queryset=Trip.objects.none(), allow_null=True, required=False,
    )

    class Meta:
        model = ChatSession
        fields = ["id", "trip_id", "title", "expires_at", "created_at", "updated_at"]
        read_only_fields = ["expires_at", "created_at", "updated_at"]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context["request"]
        if request.method == "POST":
            fields["trip_id"].queryset = Trip.objects.filter(user=request.user)
        else:
            fields["trip_id"] = serializers.IntegerField(read_only=True, allow_null=True)
        return fields

    def validate(self, attrs):
        allowed = {"title"} if self.instance is not None else {"title", "trip_id"}
        unsupported = set(self.initial_data) - allowed
        if unsupported:
            raise serializers.ValidationError({field: "이 요청에서 변경할 수 없는 필드예요."
                                               for field in sorted(unsupported)})
        if self.instance is not None and "title" not in attrs:
            raise serializers.ValidationError({"title": "수정할 제목을 입력해 주세요."})
        return attrs

    def validate_title(self, title):
        return redact_private_text(title) if title is not None else None

    def update(self, instance, validated_data):
        instance.title = validated_data["title"]
        instance.save(update_fields=["title", "updated_at"])
        return instance


class ChatMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChatMessage
        fields = ["id", "role", "content", "sequence", "created_at"]
        read_only_fields = fields


class ChatInputSerializer(serializers.Serializer):
    content = serializers.CharField(max_length=4000)

    def validate(self, attrs):
        if set(self.initial_data) != {"content"}:
            raise serializers.ValidationError({"content": "대화 내용만 입력해 주세요."})
        attrs["content"] = redact_private_text(attrs["content"])
        return attrs
