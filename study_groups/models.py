from django.db import models
from django.contrib.auth.models import User

class Category(models.Model):
    name = models.CharField(max_length=50, verbose_name="分类名称")
    description = models.TextField(blank=True, verbose_name="分类描述")

    def __str__(self):
        return self.name


class StudyGroup(models.Model):
    STATUS_CHOICES = (
        ("recruiting", "招募中"),
        ("full", "已满"),
        ("closed", "已解散"),
    )
    title = models.CharField(max_length=100, verbose_name="小组名称")
    intro = models.TextField(verbose_name="小组介绍", null=True, blank=True)
    max_num = models.PositiveIntegerField(verbose_name="最大人数")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="recruiting")
    category = models.ForeignKey(
        Category, on_delete=models.SET_NULL, null=True, blank=True, related_name="groups"
    )
    creator = models.ForeignKey(User, on_delete=models.CASCADE, related_name="created_groups", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title


class GroupApply(models.Model):
    STATUS_CHOICES = (
        ("pending", "待审核"),
        ("pass", "通过"),
        ("reject", "拒绝"),
        ("close", "关闭"),
    )
    group = models.ForeignKey(StudyGroup, on_delete=models.CASCADE, related_name="applies")
    applicant = models.ForeignKey(User, on_delete=models.CASCADE, related_name="group_applies")
    message = models.TextField(blank=True, verbose_name="申请留言")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    review_note = models.TextField(blank=True, verbose_name="审核备注")
    created_at = models.DateTimeField(auto_now_add=True)


class GroupMember(models.Model):
    ROLE_CHOICES = (
        ("leader", "组长"),
        ("member", "普通成员"),
    )
    group = models.ForeignKey(StudyGroup, on_delete=models.CASCADE, related_name="members")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="group_memberships")
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default="member")
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("group", "user")
