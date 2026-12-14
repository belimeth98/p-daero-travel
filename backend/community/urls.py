from django.urls import path

from . import views

app_name = "community"
urlpatterns = [
    path("posts/", views.PostList.as_view(), name="posts"),
    path("posts/<int:pk>/", views.PostDetail.as_view(), name="post"),
    path("posts/<int:post_id>/comments/", views.CommentList.as_view(), name="comments"),
    path("posts/<int:post_id>/comments/<int:pk>/", views.CommentDetail.as_view(), name="comment"),
]
