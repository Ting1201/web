from django.shortcuts import render

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from .forms import StudyGroupForm
from .models import GroupMember, StudyGroup


@login_required
def group_list(request):
    """小组列表。TODO: 增加关键字搜索和分页。"""
    groups = StudyGroup.objects.select_related("owner").all()
    return render(request, "study_groups/list.html", {"groups": groups})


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
