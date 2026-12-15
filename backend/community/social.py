"""Public profile projection, member-only relationship lists and idempotent actions."""
from django.contrib.auth import get_user_model
from django.db.models import Exists, OuterRef
from django.shortcuts import get_object_or_404
from rest_framework import generics, serializers
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Follow, Post, PostLike
from .views import CommunityView

User = get_user_model()


def member(pk):
    return get_object_or_404(User, pk=pk, is_active=True)


class Profile(CommunityView, generics.GenericAPIView):
    permission_classes = [AllowAny]

    def get(self, request, pk):
        user = member(pk)
        followers = user.incoming_follows.filter(follower__is_active=True)
        publications = user.posts.filter(visibility=Post.Visibility.PUBLIC)
        return Response({
            "id": user.pk, "nickname": user.nickname, "is_self": request.user.pk == pk,
            "following": followers.filter(follower_id=request.user.pk).exists(),
            "follower_count": followers.count(),
            "following_count": user.outgoing_follows.filter(following__is_active=True).count(),
            "post_count": publications.count(),
            "course_count": publications.filter(course__source_trip__isnull=False).count(),
        })


class MemberCard(serializers.ModelSerializer):
    following = serializers.BooleanField(read_only=True)

    class Meta:
        model = User
        fields = ("id", "nickname", "following")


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
        PostLike.objects.get_or_create(post=post, user=request.user)
        return Response({"liked": True, "like_count": post.likes.filter(user__is_active=True).count()})

    def delete(self, request, pk):
        PostLike.objects.filter(post=self.public_post(pk), user=request.user).delete()
        return Response(status=204)
