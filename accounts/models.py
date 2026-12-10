from django.db import models
from django.conf import settings


class UserProfile(models.Model):
    """业务身份扩展：学生默认身份，教师由管理员设置。"""

    class Role(models.TextChoices):
        STUDENT = "student", "学生"
        TEACHER = "teacher", "教师"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    display_name = models.CharField("显示名称", max_length=50, blank=True)
    phone = models.CharField("手机号", max_length=20, blank=True, db_index=True,unique=True)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STUDENT)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):  
        return f"{self.display_name or self.user.username} ({self.get_role_display()})"

# Create your models here.
