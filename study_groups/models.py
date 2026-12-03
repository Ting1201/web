from django.db import models
from django.conf import settings


class StudyGroup(models.Model):
    """学习小组。TODO: 可增加分类、公告和加入审核状态。"""

    name = models.CharField("小组名称", max_length=100, unique=True)
    description = models.TextField("小组简介", blank=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="owned_study_groups",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name


class GroupMember(models.Model):
    """用户与小组的成员关系。TODO: 维护 OWNER/MEMBER 权限。"""

    class Role(models.TextChoices):
        OWNER = "owner", "组长"
        MEMBER = "member", "组员"

    group = models.ForeignKey(StudyGroup, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="group_memberships",
    )
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.MEMBER)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["group", "user"], name="unique_group_member")
        ]

    def __str__(self):
        return f"{self.group} - {self.user}"

# Create your models here.
