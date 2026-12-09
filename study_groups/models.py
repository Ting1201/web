from django.db import models
from django.conf import settings


class StudyGroup(models.Model):
    """学习小组。TODO: 可增加分类、公告和加入审核状态。"""

    class JoinMethod(models.TextChoices):
        FREE = "free", "所有同学可自由加入"
        APPROVAL = "approval", "需要组长审核"
        INVITE = "invite", "仅邀请加入"

    name = models.CharField("小组名称", max_length=100, unique=True)
    description = models.TextField("小组简介", blank=True)
    course_tags = models.CharField("课程标签", max_length=200, blank=True)
    join_method = models.CharField(
        "加入方式", max_length=20, choices=JoinMethod.choices, default=JoinMethod.FREE
    )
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

    @property
    def abbreviation(self):
        return (self.name[:2] or "组").upper()

    @property
    def tags_list(self):
        return [tag.strip() for tag in self.course_tags.split(",") if tag.strip()]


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
