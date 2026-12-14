from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils.cache import patch_cache_control
from rest_framework import generics
from rest_framework.exceptions import NotAuthenticated, ValidationError
from rest_framework.permissions import BasePermission, IsAuthenticatedOrReadOnly, SAFE_METHODS

from .models import Comment, Post
from .serializers import CommentSerializer, PostQuery, PostSerializer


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


def posts():
    return Post.objects.select_related("author").annotate(comment_count=Count("comments"))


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
            items = posts().filter(author=self.request.user).exclude(visibility=Post.Visibility.REMOVED)
        else:
            items = posts().filter(visibility=Post.Visibility.PUBLIC)
        if board := filters.get("board_type"):
            items = items.filter(board_type=board)
        if keyword := filters.get("search"):
            items = items.filter(Q(title__icontains=keyword) | Q(body__icontains=keyword))
        if filters["ordering"] == "oldest":
            return items.order_by("created_at", "id")
        return items.order_by("-created_at", "-id")


class PostDetail(CommunityView, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = PostSerializer

    def get_queryset(self):
        visible = Q(visibility=Post.Visibility.PUBLIC)
        if self.request.user.is_authenticated:
            visible |= Q(author=self.request.user, visibility=Post.Visibility.PRIVATE)
        return posts().filter(visible)


class PublicPostComments(CommunityView):
    serializer_class = CommentSerializer

    def parent(self):
        return get_object_or_404(Post, pk=self.kwargs["post_id"], visibility=Post.Visibility.PUBLIC)

    def get_queryset(self):
        return Comment.objects.filter(post=self.parent(), post__visibility=Post.Visibility.PUBLIC).select_related("author")

    @transaction.atomic
    def perform_create(self, serializer):
        serializer.save(author=self.request.user, post=self.parent())


class CommentList(PublicPostComments, generics.ListCreateAPIView):
    pass


class CommentDetail(PublicPostComments, generics.UpdateAPIView, generics.DestroyAPIView):
    pass
