from io import BytesIO
from pathlib import Path

from django.core.files.base import ContentFile
from django.urls import reverse
from PIL import Image, ImageOps
from rest_framework import serializers

from destinations.catalog import catalog_queryset
from .models import Comment, Post, PostImage

MAX_POST_IMAGES = 10
MAX_IMAGE_BYTES = 5 * 1024 * 1024


def public_avatar_url(user):
    return f"/api/v1/users/{user.pk}/avatar/?v={Path(user.avatar.name).stem}" if user.avatar else None


class AuthoredSerializer(serializers.ModelSerializer):
    author_id = serializers.IntegerField(read_only=True)
    author_nickname = serializers.CharField(source="author.nickname", read_only=True)
    author_avatar_url = serializers.SerializerMethodField()
    is_author = serializers.SerializerMethodField()

    def get_author_avatar_url(self, obj):
        return public_avatar_url(obj.author)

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


class PostImageSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = PostImage
        fields = ("id", "url")

    def get_url(self, obj):
        return reverse("community:post-image", args=[obj.post_id, obj.pk])


def normalize_post_image(upload):
    """Re-encode so that location and other metadata in the original never get published."""
    if upload.size > MAX_IMAGE_BYTES:
        raise serializers.ValidationError("사진은 한 장에 5 MiB 이하여야 해요.")
    try:
        with Image.open(upload, formats=("JPEG", "PNG", "WEBP")) as source:
            if source.width * source.height > 16_000_000:
                raise serializers.ValidationError("사진은 1,600만 픽셀 이하여야 해요.")
            if getattr(source, "is_animated", False):
                raise serializers.ValidationError("움직이지 않는 사진을 선택해 주세요.")
            with ImageOps.exif_transpose(source) as oriented:
                oriented.thumbnail((1600, 1600))
                mode = "RGBA" if oriented.has_transparency_data else "RGB"
                with oriented.convert(mode) as normalized, BytesIO() as output:
                    normalized.info.clear()
                    normalized.save(output, format="WEBP", quality=85)
                    return ContentFile(output.getvalue())
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise serializers.ValidationError("유효한 JPEG, PNG 또는 WebP 사진을 올려 주세요.") from None


class PostImageUploadSerializer(serializers.Serializer):
    images = serializers.ListField(child=serializers.FileField(), allow_empty=False,
                                   max_length=MAX_POST_IMAGES, write_only=True)

    def validate_images(self, uploads):
        return [normalize_post_image(upload) for upload in uploads]


class PostSerializer(AuthoredSerializer):
    visibility = serializers.ChoiceField(choices=["PUBLIC", "PRIVATE"], required=False)
    destination_id = serializers.IntegerField(min_value=1, max_value=2**63-1, required=False, allow_null=True)
    comment_count = serializers.IntegerField(read_only=True, default=0)
    course_id = serializers.IntegerField(source="course.pk", read_only=True, allow_null=True)
    like_count = serializers.IntegerField(read_only=True, default=0)
    liked = serializers.BooleanField(read_only=True, default=False)
    images = PostImageSerializer(many=True, read_only=True)

    class Meta:
        model = Post
        fields = ("id", "board_type", "title", "body", "visibility", "destination_id", "course_id",
                  "author_id", "author_nickname", "author_avatar_url", "is_author", "comment_count", "like_count", "liked", "images",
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
        fields = ("id", "body", "author_id", "author_nickname", "author_avatar_url", "is_author", "created_at", "updated_at")


class PostQuery(serializers.Serializer):
    author_id = serializers.IntegerField(min_value=1, max_value=2**63-1, required=False)
    following = serializers.BooleanField(default=False)
    board_type = serializers.ChoiceField(choices=Post.Board.choices, required=False)
    search = serializers.CharField(max_length=200, required=False, allow_blank=True)
    ordering = serializers.ChoiceField(choices=["recent", "oldest"], default="recent")
    mine = serializers.BooleanField(default=False)
    page = serializers.IntegerField(min_value=1, required=False)
    page_size = serializers.IntegerField(min_value=1, max_value=100, required=False)
