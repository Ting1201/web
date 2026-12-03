from django.contrib import admin

from .models import UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "display_name", "role", "created_at")
    list_filter = ("role",)
    search_fields = ("user__username", "display_name")

# Register your models here.
