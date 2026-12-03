from django.contrib import admin

from .models import Question


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ("title", "group", "author", "status", "created_at")
    list_filter = ("status", "group")
    search_fields = ("title", "content", "knowledge_point")

# Register your models here.
