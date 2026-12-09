from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def is_teacher(user):
    """判断当前用户是否为教师。"""
    if not getattr(user, "is_authenticated", False):
        return False
    if getattr(user, "is_superuser", False):
        return True
    profile = getattr(user, "profile", None)
    return bool(profile and profile.role == "teacher")


def is_question_author(user, question):
    """判断用户是否为问题发布者。"""
    return bool(
        getattr(user, "is_authenticated", False)
        and question.author_id == user.id
    )


def teacher_required(view_func):
    """教师专属页面装饰器。TODO: 增加管理员兼容和单元测试。"""

    @wraps(view_func)
    @login_required
    def wrapped(request, *args, **kwargs):
        if not is_teacher(request.user):
            raise PermissionDenied("只有教师可以访问该页面。")
        return view_func(request, *args, **kwargs)

    return wrapped


def is_group_member(user, group):
    """判断用户是否属于指定学习小组。"""
    if not getattr(user, "is_authenticated", False):
        return False
    return user.group_memberships.filter(group=group).exists()


def can_view_question(user, question):
    """问题可见性：教师可查看全部，学生仅查看自己所在小组的问题。"""
    return is_teacher(user) or is_group_member(user, question.group)


def can_accept_answer(user, question):
    """只有提问者在问题待解决时可以采纳答案。"""
    return (
        is_question_author(user, question)
        and question.status == question.Status.PENDING
    )
