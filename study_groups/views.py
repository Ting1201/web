from django.shortcuts import render

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from .forms import StudyGroupForm
from .models import GroupMember, StudyGroup


@login_required
def group_list(request):
    """小组列表，支持关键字搜索与加入/创建状态筛选。"""
    query = request.GET.get("q", "").strip()
    filter_type = request.GET.get("filter", "all")
    groups = StudyGroup.objects.select_related("owner").annotate(
        member_count=Count("memberships", distinct=True),
        pending_count=Count(
            "questions", filter=Q(questions__status="pending"), distinct=True
        ),
    )
    if query:
        groups = groups.filter(Q(name__icontains=query) | Q(description__icontains=query) | Q(course_tags__icontains=query))
    if filter_type == "joined":
        groups = groups.filter(memberships__user=request.user)
    elif filter_type == "created":
        groups = groups.filter(owner=request.user)
    context = {
        "groups": groups,
        "query": query,
        "filter_type": filter_type,
        "total_count": StudyGroup.objects.count(),
        "joined_count": StudyGroup.objects.filter(memberships__user=request.user).distinct().count(),
    }
    return render(request, "study_groups/list.html", context)


@login_required
def group_detail(request, pk):
    """小组详情。TODO: 只允许组员或教师查看内部问题。"""
    group = get_object_or_404(StudyGroup, pk=pk)
    return render(request, "study_groups/detail.html", {"group": group})


@login_required
def group_create(request):
    """创建小组，并把创建者同时登记为组长。"""
    form = StudyGroupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        group = form.save(commit=False)
        group.owner = request.user
        group.save()
        GroupMember.objects.create(
            group=group,
            user=request.user,
            role=GroupMember.Role.OWNER,
        )
        messages.success(request, "学习小组创建成功。")
        return redirect("study_groups:detail", pk=group.pk)
    return render(request, "study_groups/form.html", {"form": form, "title": "创建学习小组"})


@login_required
@require_POST
def group_join(request, pk):
    """加入小组。TODO: 支持审核或邀请码。"""
    group = get_object_or_404(StudyGroup, pk=pk)
    GroupMember.objects.get_or_create(group=group, user=request.user)
    messages.success(request, "已加入学习小组。")
    return redirect("study_groups:detail", pk=pk)

# Create your views here.
