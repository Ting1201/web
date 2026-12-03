from django.shortcuts import render

from django.db.models import Count

from common.permissions import teacher_required
from questions.models import Question


@teacher_required
def teacher_dashboard(request):
    """教师数据看板。

    TODO:
    1. 按班级或小组筛选统计范围。
    2. 增加按知识点分组的困难问题图表。
    3. 导出 CSV 或分页查看。
    """
    unresolved = Question.objects.filter(status=Question.Status.PENDING)
    unresolved_count = unresolved.count()
    top_five = (
        unresolved.select_related("group", "author")
        .annotate(answer_count=Count("answers"))
        .order_by("-answer_count", "created_at")[:5]
    )
    return render(
        request,
        "dashboard/teacher_dashboard.html",
        {"unresolved_count": unresolved_count, "top_five": top_five},
    )

# Create your views here.
