from uuid import uuid4

from django.db import transaction
from django.db.models import Count, Exists, F, OuterRef, Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils.cache import patch_cache_control
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics, status
from rest_framework.exceptions import NotAuthenticated, NotFound, PermissionDenied, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny, BasePermission, IsAuthenticated, IsAuthenticatedOrReadOnly, SAFE_METHODS
from rest_framework.response import Response
from rest_framework.views import APIView

from destinations.catalog import catalog_queryset
from .models import Comment, Follow, Post, PostImage, PostLike
from .serializers import (MAX_POST_IMAGES, CommentSerializer, PostImageSerializer,
                          PostImageUploadSerializer, PostQuery, PostSerializer)


class AuthorOrReadOnly(BasePermission):
    def has_object_permission(self, request, view, obj):
        return request.method in SAFE_METHODS or request.user.pk == obj.author_id


class CommunityView:
    permission_classes = [IsAuthenticatedOrReadOnly, AuthorOrReadOnly]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def perform_create(self, serializer):
        serializer.save(author=self.request.user)

    def finalize_response(self, *args, **kwargs):
        response = super().finalize_response(*args, **kwargs)
        patch_cache_control(response, private=True, no_store=True)
        return response


def posts(user):
    return Post.objects.filter(author__is_active=True).select_related("author", "course").prefetch_related("images").annotate(
        destination_available=Exists(catalog_queryset().filter(pk=OuterRef("destination_id"))),
        comment_count=Count("comments", filter=Q(comments__author__is_active=True), distinct=True),
        # Authors cannot like their own post; likes saved before that rule are not counted.
        like_count=Count("likes", filter=Q(likes__user__is_active=True) & (
            Q(likes__user_id__lt=F("author_id")) | Q(likes__user_id__gt=F("author_id"))), distinct=True),
        liked=Exists(PostLike.objects.filter(post=OuterRef("pk"), user_id=user.pk)),
    )


class PostList(CommunityView, generics.ListCreateAPIView):
    serializer_class = PostSerializer

    def get_queryset(self):
        query = PostQuery(data=self.request.query_params)
        unknown = set(self.request.query_params) - set(query.fields)
        if unknown:
            raise ValidationError({name: ["지원하지 않는 검색 조건입니다."] for name in unknown})
        query.is_valid(raise_exception=True)
        filters = query.validated_data
        if filters["mine"]:
            if not self.request.user.is_authenticated:
                raise NotAuthenticated()
            items = posts(self.request.user).filter(author=self.request.user).exclude(visibility=Post.Visibility.REMOVED)
        else:
            items = posts(self.request.user).filter(visibility=Post.Visibility.PUBLIC)
        if filters["following"]:
            if not self.request.user.is_authenticated:
                raise NotAuthenticated()
            items = items.filter(author_id__in=Follow.objects.filter(
                follower=self.request.user).values("following_id"))
        if author := filters.get("author_id"):
            items = items.filter(author_id=author)
        if board := filters.get("board_type"):
            items = items.filter(board_type=board)
        if keyword := filters.get("search"):
            items = items.filter(Q(title__icontains=keyword) | Q(body__icontains=keyword))
        if filters["ordering"] == "oldest":
            return items.order_by("created_at", "id")
        return items.order_by("-created_at", "-id")


def readable(user):
    visible = Q(visibility=Post.Visibility.PUBLIC)
    if user.is_authenticated:
        visible |= Q(author=user, visibility=Post.Visibility.PRIVATE)
    return visible


class PostDetail(CommunityView, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = PostSerializer

    def get_queryset(self):
        return posts(self.request.user).filter(readable(self.request.user))


def own_post(request, pk):
    post = get_object_or_404(Post.objects.filter(readable(request.user), author__is_active=True), pk=pk)
    if post.author_id != request.user.pk:
        raise PermissionDenied()
    return post


@method_decorator(never_cache, name="dispatch")
class PostImageList(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser]

    def post(self, request, post_id):
        post = own_post(request, post_id)
        serializer = PostImageUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        uploads = serializer.validated_data["images"]
        saved = []
        try:
            with transaction.atomic():
                # The write takes the lock first, so concurrent uploads cannot both pass the limit.
                Post.objects.filter(pk=post.pk).update(visibility=F("visibility"))
                if post.images.count() + len(uploads) > MAX_POST_IMAGES:
                    raise ValidationError({"images": [f"사진은 게시글당 {MAX_POST_IMAGES}장까지 올릴 수 있어요."]})
                for upload in uploads:
                    row = PostImage(post=post)
                    row.image.save(f"{uuid4().hex}.webp", upload, save=False)
                    saved.append(row.image)
                    row.save()
        except Exception:
            for image in saved:
                image.storage.delete(image.name)
            raise
        data = PostImageSerializer(post.images.all(), many=True).data
        return Response(data, status=status.HTTP_201_CREATED)


@method_decorator(never_cache, name="dispatch")
class PostImageDetail(APIView):
    def get_permissions(self):
        return [AllowAny() if self.request.method in SAFE_METHODS else IsAuthenticated()]

    def perform_content_negotiation(self, request, force=False):
        # FileResponse writes the image directly. API errors still use JSON.
        renderer = self.get_renderers()[0]
        return renderer, renderer.media_type

    def get(self, request, post_id, pk):
        row = get_object_or_404(
            PostImage.objects.filter(post__in=Post.objects.filter(readable(request.user), author__is_active=True)),
            pk=pk, post_id=post_id,
        )
        try:
            file = row.image.open("rb")
        except FileNotFoundError:
            raise NotFound() from None
        return FileResponse(file, content_type="image/webp")

    @transaction.atomic
    def delete(self, request, post_id, pk):
        get_object_or_404(own_post(request, post_id).images, pk=pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PublicPostComments(CommunityView):
    serializer_class = CommentSerializer

    def parent(self):
        return get_object_or_404(Post, pk=self.kwargs["post_id"], author__is_active=True, visibility=Post.Visibility.PUBLIC)

    def get_queryset(self):
        return Comment.objects.filter(post=self.parent(), post__visibility=Post.Visibility.PUBLIC,
                                      author__is_active=True).select_related("author")

    @transaction.atomic
    def perform_create(self, serializer):
        serializer.save(author=self.request.user, post=self.parent())


class CommentList(PublicPostComments, generics.ListCreateAPIView):
    pass


class CommentDetail(PublicPostComments, generics.UpdateAPIView, generics.DestroyAPIView):
    pass
