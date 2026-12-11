from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    nickname = models.CharField("닉네임", max_length=50)

    REQUIRED_FIELDS = ["nickname"]
