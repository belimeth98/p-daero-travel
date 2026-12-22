"""Public profile projection, member-only relationship lists and idempotent actions."""
from pathlib import Path

from django.contrib.auth import get_user_model
from django.db.models import Exists, OuterRef
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework.exceptions import NotFound
from rest_framework import generics, serializers
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Follow, Post, PostLike
from .views import CommunityView

User = get_user_model()


def member(pk):
    return get_object_or_404(User, pk=pk, is_active=True)


def public_avatar_url(user):
    return f"/api/v1/users/{user.pk}/avatar/?v={Path(user.avatar.name).stem}" if user.avatar else None


class Profile(CommunityView, generics.GenericAPIView):
    permission_classes = [AllowAny]

    def get(self, request, pk):
        user = member(pk)
        followers = user.incoming_follows.filter(follower__is_active=True)
        publications = user.posts.filter(visibility=Post.Visibility.PUBLIC)
        return Response({
            "id": user.pk, "nickname": user.nickname, "is_self": request.user.pk == pk,
            "avatar_url": public_avatar_url(user),
            "following": followers.filter(follower_id=request.user.pk).exists(),
            "follower_count": followers.count(),
            "following_count": user.outgoing_follows.filter(following__is_active=True).count(),
            "post_count": publications.count(),
            "course_count": publications.filter(course__source_trip__isnull=False).count(),
        })


@method_decorator(never_cache, name="dispatch")
class PublicAvatar(APIView):
    """The profile photo of an active member, shown on the public profile."""
    permission_classes = [AllowAny]

    def perform_content_negotiation(self, request, force=False):
        # FileResponse writes the PNG directly. API errors still use JSON.
        renderer = self.get_renderers()[0]
        return renderer, renderer.media_type

    def get(self, request, pk):
        avatar = member(pk).avatar
        if not avatar:
            raise NotFound()
        try:
            file = avatar.open("rb")
        except FileNotFoundError:
            raise NotFound() from None
        return FileResponse(file, content_type="image/png")


class MemberCard(serializers.ModelSerializer):
    following = serializers.BooleanField(read_only=True)
    avatar_url = serializers.SerializerMethodField()

    def get_avatar_url(self, user):
        return public_avatar_url(user)

    class Meta:
        model = User
        fields = ("id", "nickname", "following", "avatar_url")


class Relationships(CommunityView, generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = MemberCard
    followers = False

    def get_queryset(self):
        target = member(self.kwargs["pk"])
        users = User.objects.filter(is_active=True)
        if self.followers:
            users = users.filter(outgoing_follows__following=target).order_by("-outgoing_follows__id")
        else:
            users = users.filter(incoming_follows__follower=target).order_by("-incoming_follows__id")
        return users.annotate(following=Exists(Follow.objects.filter(
            follower=self.request.user, following=OuterRef("pk"))))


class MemberAction(CommunityView, APIView):
    http_method_names = ["put", "delete", "options"]
    permission_classes = [IsAuthenticated]


class FollowAction(MemberAction):
    def put(self, request, pk):
        target = member(pk)
        if target == request.user:
            raise serializers.ValidationError("나 자신을 팔로우할 수 없어요.")
        Follow.objects.get_or_create(follower=request.user, following=target)
        return Response({"following": True})

    def delete(self, request, pk):
        Follow.objects.filter(follower=request.user, following=member(pk)).delete()
        return Response(status=204)


class LikeAction(MemberAction):
    def public_post(self, pk):
        return get_object_or_404(Post, pk=pk, author__is_active=True, visibility=Post.Visibility.PUBLIC)

    def put(self, request, pk):
        post = self.public_post(pk)
        if post.author_id == request.user.pk:
            raise serializers.ValidationError("내가 쓴 글에는 좋아요를 누를 수 없어요.")
        PostLike.objects.get_or_create(post=post, user=request.user)
        likes = post.likes.filter(user__is_active=True).exclude(user_id=post.author_id)
        return Response({"liked": True, "like_count": likes.count()})

    def delete(self, request, pk):
        PostLike.objects.filter(post=self.public_post(pk), user=request.user).delete()
        return Response(status=204)
