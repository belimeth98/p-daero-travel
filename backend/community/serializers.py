from rest_framework import serializers

from destinations.catalog import catalog_queryset
from .models import Comment, Post


class AuthoredSerializer(serializers.ModelSerializer):
    author_id = serializers.IntegerField(read_only=True)
    author_nickname = serializers.CharField(source="author.nickname", read_only=True)
    is_author = serializers.SerializerMethodField()

    def get_is_author(self, obj):
        return self.context["request"].user.pk == obj.author_id

    def to_internal_value(self, data):
        if isinstance(data, dict):
            writable = {name for name, field in self.fields.items() if not field.read_only}
            unknown = data.keys() - writable
            if unknown:
                raise serializers.ValidationError({key: ["수정할 수 없는 필드입니다."] for key in unknown})
            if not data:
                raise serializers.ValidationError("입력할 내용을 확인해 주세요.")
        return super().to_internal_value(data)


class PostSerializer(AuthoredSerializer):
    visibility = serializers.ChoiceField(choices=["PUBLIC", "PRIVATE"], required=False)
    destination_id = serializers.IntegerField(min_value=1, max_value=2**63-1, required=False, allow_null=True)
    comment_count = serializers.IntegerField(read_only=True, default=0)
    course_id = serializers.IntegerField(source="course.pk", read_only=True, allow_null=True)
    like_count = serializers.IntegerField(read_only=True, default=0)
    liked = serializers.BooleanField(read_only=True, default=False)

    class Meta:
        model = Post
        fields = ("id", "board_type", "title", "body", "visibility", "destination_id", "course_id",
                  "author_id", "author_nickname", "is_author", "comment_count", "like_count", "liked",
                  "created_at", "updated_at")

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # List/detail lookups use an annotation. Fresh writes need a new availability check.
        if instance.destination_id:
            available = getattr(instance, "destination_available", None)
            if available is None:
                available = catalog_queryset().filter(pk=instance.destination_id).exists()
            if not available:
                data["destination_id"] = None
        return data

    def update(self, instance, validated_data):
        instance.__dict__.pop("destination_available", None)
        return super().update(instance, validated_data)

    def validate(self, attrs):
        board = attrs.get("board_type", getattr(self.instance, "board_type", None))
        destination = attrs.get("destination_id", getattr(self.instance, "destination_id", None))
        if self.instance and hasattr(self.instance, "course") and (board != Post.Board.REVIEW or destination):
            raise serializers.ValidationError("공유 코스의 게시판과 관광지는 변경할 수 없어요.")
        if destination is not None:
            if board != Post.Board.REVIEW:
                raise serializers.ValidationError({"destination_id": "여행 후기에만 관광지를 연결할 수 있어요."})
            if destination != getattr(self.instance, "destination_id", None) and not catalog_queryset().filter(pk=destination).exists():
                raise serializers.ValidationError({"destination_id": "선택할 수 없는 관광지입니다."})
        return attrs


class CommentSerializer(AuthoredSerializer):
    class Meta:
        model = Comment
        fields = ("id", "body", "author_id", "author_nickname", "is_author", "created_at", "updated_at")


class PostQuery(serializers.Serializer):
    author_id = serializers.IntegerField(min_value=1, max_value=2**63-1, required=False)
    following = serializers.BooleanField(default=False)
    board_type = serializers.ChoiceField(choices=Post.Board.choices, required=False)
    search = serializers.CharField(max_length=200, required=False, allow_blank=True)
    ordering = serializers.ChoiceField(choices=["recent", "oldest"], default="recent")
    mine = serializers.BooleanField(default=False)
    page = serializers.IntegerField(min_value=1, required=False)
    page_size = serializers.IntegerField(min_value=1, max_value=100, required=False)
