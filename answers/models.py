from django.db import models
from django.conf import settings

from questions.models import Question


class Answer(models.Model):
    """问题的回答。最佳答案只能通过采纳流程设置。"""

    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="answers")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="answers",
    )
    content = models.TextField("回答内容")
    like_count = models.PositiveIntegerField("点赞数", default=0)
    is_accepted = models.BooleanField("是否为最佳答案", default=False)
    accepted_at = models.DateTimeField("采纳时间", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_accepted", "-like_count", "created_at"]

    def __str__(self):
        return f"{self.question.title} - {self.author.username}"


class AnswerLike(models.Model):
    """点赞记录，保证同一用户对同一回答最多点赞一次。"""

    answer = models.ForeignKey(Answer, on_delete=models.CASCADE, related_name="likes")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="answer_likes",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["answer", "user"], name="unique_answer_like")
        ]

# Create your models here.
