from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class PdaeroUserAdmin(UserAdmin):
    fieldsets = (*UserAdmin.fieldsets, ("P대로 프로필", {"fields": ("nickname",)}))
    add_fieldsets = (
        *UserAdmin.add_fieldsets,
        ("P대로 프로필", {"fields": ("nickname",)}),
    )
