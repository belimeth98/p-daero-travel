from django.urls import path

from . import challenges, courses, social, views

app_name = "community"
urlpatterns = [
    path("users/<int:pk>/", social.Profile.as_view()),
    path("users/<int:pk>/avatar/", social.PublicAvatar.as_view()),
    path("users/<int:pk>/follow/", social.FollowAction.as_view()),
    path("users/<int:pk>/followers/", social.Relationships.as_view(followers=True)),
    path("users/<int:pk>/following/", social.Relationships.as_view()),
    path("posts/<int:pk>/like/", social.LikeAction.as_view()),
    path("challenges/", challenges.ChallengeList.as_view()),
    path("challenges/<int:pk>/", challenges.ChallengeDetail.as_view()),
    path("challenges/<int:pk>/participation/", challenges.Participation.as_view()),
    path("courses/", courses.Courses.as_view()),
    path("courses/<int:pk>/", courses.CourseDetail.as_view()),
    path("courses/<int:pk>/copies/", courses.CopyCourse.as_view()),
    path("trips/<int:tid>/course-preview/", courses.Preview.as_view()),
    path("posts/", views.PostList.as_view(), name="posts"),
    path("posts/<int:pk>/", views.PostDetail.as_view(), name="post"),
    path("posts/<int:post_id>/images/", views.PostImageList.as_view(), name="post-images"),
    path("posts/<int:post_id>/images/<int:pk>/", views.PostImageDetail.as_view(), name="post-image"),
    path("posts/<int:post_id>/comments/", views.CommentList.as_view(), name="comments"),
    path("posts/<int:post_id>/comments/<int:pk>/", views.CommentDetail.as_view(), name="comment"),
]
