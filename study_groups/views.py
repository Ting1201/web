from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from django.db.models import Q, Count
from django.http import HttpResponseRedirect
from django.urls import reverse

from .models import StudyGroup, Category, GroupApply, GroupMember
from .forms import GroupForm, ApplyMessageForm

@login_required
def group_list(request):
    keyword = request.GET.get("q", "").strip()
    filter_type = request.GET.get("filter", "all")

    groups = StudyGroup.objects.annotate(member_count=Count("members", distinct=True))

    if keyword:
        groups = groups.filter(Q(title__icontains=keyword) | Q(intro__icontains=keyword))

    joined_ids = request.user.group_memberships.values_list("group_id", flat=True)
    if filter_type == "joined":
        groups = groups.filter(id__in=joined_ids)
    elif filter_type == "created":
        groups = groups.filter(creator=request.user)

    groups = groups.order_by("-created_at")

    context = {
        "groups": groups,
        "categories": Category.objects.all(),
        "total_count": StudyGroup.objects.count(),
        "joined_count": len(set(joined_ids)),
        "query": keyword,
        "filter_type": filter_type,
    }
    return render(request, "study_groups/list.html", context)

@login_required
def group_create(request):
    if request.method == "POST":
        form = GroupForm(request.POST)
        if form.is_valid():
            g = form.save(commit=False)
            g.creator = request.user
            g.save()
            # 创建人自动成为组长
            GroupMember.objects.create(group=g, user=request.user, role="leader")
            messages.success(request, "小组创建成功")
            return redirect("study_groups:detail", pk=g.pk)
    else:
        form = GroupForm()
    return render(request, "study_groups/form.html", {"form": form})

@login_required
def group_detail(request, pk):
    group = get_object_or_404(StudyGroup, pk=pk)
    is_member = GroupMember.objects.filter(group=group, user=request.user).exists()
    has_apply = GroupApply.objects.filter(
        group=group, applicant=request.user, status="pending"
    ).exists()
    members = group.members.select_related("user")
    is_leader = group.creator_id == request.user.id
    return render(request, "study_groups/detail.html", {
        "group": group,
        "members": members,
        "other_members": members.exclude(user=request.user),
        "questions": group.questions.all()[:10],
        "is_member": is_member,
        "is_leader": is_leader,
        "has_apply": has_apply,
        "pending_applies": group.applies.filter(status="pending").select_related("applicant") if is_leader else [],
        "single_member": members.count() == 1,
    })

@login_required
def group_apply(request, pk):
    """提交加入申请。审核条件在提交前先做一遍，避免产生无效申请。"""
    group = get_object_or_404(StudyGroup, pk=pk)

    if request.method != "POST":
        return redirect("study_groups:detail", pk=pk)

    # 条件1：小组必须处于招募中
    if group.status == "full":
        messages.error(request, "该小组人数已满，无法申请")
        return redirect("study_groups:detail", pk=pk)
    if group.status != "recruiting":
        messages.error(request, "该小组已解散，无法申请")
        return redirect("study_groups:detail", pk=pk)

    # 条件2：不能是已加入的成员（包含组长）
    if GroupMember.objects.filter(group=group, user=request.user).exists():
        messages.error(request, "你已经是小组成员，无需重复申请")
        return redirect("study_groups:detail", pk=pk)

    # 条件3：人数已到上限时直接置为已满，不再接收申请
    if group.members.count() >= group.max_num:
        group.status = "full"
        group.save(update_fields=["status"])
        messages.error(request, "该小组人数已满，无法申请")
        return redirect("study_groups:detail", pk=pk)

    # 条件4：不能重复提交待审核的申请
    if GroupApply.objects.filter(group=group, applicant=request.user, status="pending").exists():
        messages.error(request, "你已提交申请，请等待组长审核")
        return redirect("study_groups:detail", pk=pk)

    # 条件5：申请留言必须是有效内容（表单里做长度与空值校验）
    form = ApplyMessageForm(request.POST)
    if not form.is_valid():
        for field, errors in form.errors.items():
            for error in errors:
                messages.error(request, error)
        return redirect("study_groups:detail", pk=pk)

    apply = form.save(commit=False)
    apply.group = group
    apply.applicant = request.user
    apply.save()
    messages.success(request, "申请已提交，等待组长审核")
    return redirect("study_groups:detail", pk=pk)

@login_required
def apply_review(request, pk):
    """组长审核加入申请。通过/拒绝都要满足下面的审核条件。"""
    apply_obj = get_object_or_404(GroupApply, pk=pk)
    group = apply_obj.group

    if request.method != "POST":
        return redirect("study_groups:detail", pk=group.pk)

    # 条件1：只有组长（创建人）有审核权限
    if group.creator != request.user:
        messages.error(request, "只有组长可以审核加入申请")
        return redirect("study_groups:detail", pk=group.pk)

    # 条件2：只能审核「待审核」状态的申请，避免重复处理
    if apply_obj.status != "pending":
        messages.error(request, "该申请已处理过，不能重复审核")
        return redirect("study_groups:detail", pk=group.pk)

    # 条件3：动作必须是明确的操作
    action = request.POST.get("action")
    if action not in ("pass", "reject"):
        messages.error(request, "无效的审核操作")
        return redirect("study_groups:detail", pk=group.pk)

    note = request.POST.get("note", "").strip()
    apply_obj.review_note = note

    if action == "pass":
        # 条件4：小组已满 / 已解散时不允许再放入新人
        if group.status == "closed":
            messages.error(request, "小组已解散，无法通过申请")
            return redirect("study_groups:detail", pk=group.pk)
        if group.members.count() >= group.max_num:
            group.status = "full"
            group.save(update_fields=["status"])
            apply_obj.status = "reject"
            apply_obj.review_note = note or "小组人数已满，自动拒绝"
            apply_obj.save()
            messages.error(request, "小组人数已满，该申请已自动拒绝")
            return redirect("study_groups:detail", pk=group.pk)

        # 条件5：申请人不能已经是成员（防止重复入组）
        GroupMember.objects.get_or_create(
            group=group, user=apply_obj.applicant, defaults={"role": "member"},
        )
        apply_obj.status = "pass"

        # 达到上限则关闭招募
        if group.members.count() >= group.max_num:
            group.status = "full"
            group.save(update_fields=["status"])
        messages.success(request, "已通过申请，申请人已加入小组")
    else:
        apply_obj.status = "reject"
        if not note:
            apply_obj.review_note = "未填写拒绝理由"
        messages.success(request, "已拒绝该申请")

    apply_obj.save()
    return redirect("study_groups:detail", pk=group.pk)

@login_required
def member_list(request, pk):
    group = get_object_or_404(StudyGroup, pk=pk)
    if not GroupMember.objects.filter(group=group, user=request.user).exists():
        messages.error(request, "只有成员可以查看成员列表")
        return redirect("study_groups:detail", pk=pk)
    members = group.members.select_related("user")
    return render(request, "study_groups/member_list.html", {
        "group": group,
        "members": members,
    })

@login_required
def group_quit(request, pk):
    group = get_object_or_404(StudyGroup, pk=pk)
    mem = get_object_or_404(GroupMember, group=group, user=request.user)
    other_members = group.members.exclude(user=request.user)

    # 组长：还有别人时必须先移交，只剩自己一人时直接解散
    if mem.role == "leader":
        if other_members.exists():
            messages.error(request, "组长不能直接退出，请在下方「组长管理」中移交组长或解散小组")
            # 带上锚点，跳转到详情页的组长管理区块
            return HttpResponseRedirect(
                reverse("study_groups:detail", kwargs={"pk": pk}) + "#leader-manage"
            )
        _dissolve_group(group)
        messages.success(request, "小组只剩你一人，已自动解散")
        return redirect("study_groups:list")

    mem.delete()
    messages.success(request, "已退出小组")
    return redirect("study_groups:list")


def _dissolve_group(group):
    """解散小组：状态置为已解散，关闭待审核申请，清空成员。"""
    group.status = "closed"
    group.save(update_fields=["status"])
    group.applies.filter(status="pending").update(status="close")
    group.members.all().delete()


@login_required
def transfer_leader(request, pk):
    """组长把组长身份移交给组内其他成员。"""
    group = get_object_or_404(StudyGroup, pk=pk)
    if request.method != "POST":
        return redirect("study_groups:detail", pk=pk)

    if group.creator != request.user:
        messages.error(request, "只有组长可以移交组长")
        return redirect("study_groups:detail", pk=pk)

    if group.status == "closed":
        messages.error(request, "小组已解散，无法移交")
        return redirect("study_groups:detail", pk=pk)

    member_id = request.POST.get("member_id")
    target = GroupMember.objects.filter(
        group=group, pk=member_id
    ).exclude(user=request.user).select_related("user").first()
    if target is None:
        messages.error(request, "请选择组内其他成员作为新组长")
        return redirect("study_groups:detail", pk=pk)

    with transaction.atomic():
        GroupMember.objects.filter(group=group, user=request.user).update(role="member")
        target.role = "leader"
        target.save(update_fields=["role"])
        # StudyGroup.creator 就是「当前组长」，必须同步，否则审核权限会错位
        group.creator = target.user
        group.save(update_fields=["creator"])

    messages.success(request, f"已把组长移交给 {target.user.profile.display_name or target.user.username}")
    return redirect("study_groups:detail", pk=pk)


@login_required
def dissolve_group(request, pk):
    """组长解散小组。"""
    group = get_object_or_404(StudyGroup, pk=pk)
    if request.method != "POST":
        return redirect("study_groups:detail", pk=pk)

    if group.creator != request.user:
        messages.error(request, "只有组长可以解散小组")
        return redirect("study_groups:detail", pk=pk)

    if group.status == "closed":
        messages.error(request, "该小组已经解散")
        return redirect("study_groups:detail", pk=pk)

    _dissolve_group(group)
    messages.success(request, "小组已解散")
    return redirect("study_groups:list")
