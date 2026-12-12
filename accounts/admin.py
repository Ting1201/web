from django.contrib import admin

from .models import UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "phone", "role", "created_at")
    list_editable = ("role",)
    search_fields = ("user__username", "phone")
    list_filter = ("role", "created_at")
    ordering = ("-created_at",)
