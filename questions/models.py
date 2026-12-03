from django.db import models
from django.conf import settings

from study_groups.models import StudyGroup


class Question(models.Model):
    """知识点问题。ORM 关系中 Answer.question 反向名称是 answers。"""

    class Status(models.TextChoices):
        PENDING = "pending", "待解决"
        RESOLVED = "resolved", "已解决"

    group = models.ForeignKey(StudyGroup, on_delete=models.CASCADE, related_name="questions")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="questions",
    )
    title = models.CharField("问题标题", max_length=200)
    knowledge_point = models.CharField("知识点", max_length=100, blank=True)
    content = models.TextField("问题详情")
    status = models.CharField(
        "状态", max_length=10, choices=Status.choices, default=Status.PENDING
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    @property
    def accepted_answer(self):
        return self.answers.filter(is_accepted=True).first()

# Create your models here.
