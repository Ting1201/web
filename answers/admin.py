from django.contrib import admin

from .models import Answer, AnswerLike


@admin.register(Answer)
class AnswerAdmin(admin.ModelAdmin):
    list_display = ("question", "author", "like_count", "is_accepted", "created_at")
    list_filter = ("is_accepted",)
    search_fields = ("content", "author__username", "question__title")


@admin.register(AnswerLike)
class AnswerLikeAdmin(admin.ModelAdmin):
    list_display = ("answer", "user", "created_at")

# Register your models here.
