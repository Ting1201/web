"""项目级公共视图。"""
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import render

from answers.models import Answer
from questions.models import Question
from study_groups.models import GroupApply, StudyGroup

@login_required
def home(request):
    """工作台首页：展示个人数据与最近动态。"""
    user = request.user
    user_group_ids = user.group_memberships.values_list("group_id", flat=True)

    my_groups = StudyGroup.objects.filter(id__in=user_group_ids).annotate(
        member_count=Count("members", distinct=True),
        pending_count=Count(
            "questions", filter=Q(questions__status=Question.Status.PENDING), distinct=True
        ),
    )[:3]

    recent_questions = Question.objects.filter(group_id__in=user_group_ids).select_related(
        "group", "author"
    ).annotate(
        answer_count=Count("answers", distinct=True)
    ).order_by("-updated_at")[:3]

    pending_applies = GroupApply.objects.filter(
        group__creator=user, status="pending"
    ).select_related("group", "applicant").order_by("-created_at")[:5]

    context = {
        "my_groups": my_groups,
        "recent_questions": recent_questions,
        "pending_applies": pending_applies,
        "pending_apply_count": GroupApply.objects.filter(group__creator=user, status="pending").count(),
        "group_count": my_groups.count(),
        "my_question_count": Question.objects.filter(author=user).count(),
        "my_resolved_count": Question.objects.filter(author=user, status=Question.Status.RESOLVED).count(),
        "received_answer_count": Answer.objects.filter(question__author=user).count(),
        "pending_question_count": Question.objects.filter(
            group_id__in=user_group_ids, status=Question.Status.PENDING
        ).count(),
    }
    return render(request, "home.html", context)
