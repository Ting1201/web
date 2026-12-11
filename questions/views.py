from django.shortcuts import render

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q

from common.permissions import (
    can_accept_answer,
    can_view_question,
    is_group_member,
    is_question_author,
    is_teacher,
)
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.decorators.http import require_POST

from answers.models import Answer
from .forms import QuestionForm, QuestionSearchForm
from .models import Question


@login_required
def question_list(request):
    """问题列表与检索。TODO: 根据组员身份限制可见范围。"""
    form = QuestionSearchForm(request.GET or None)
    visible_questions = Question.objects.all()
    if not is_teacher(request.user):
        group_ids = request.user.group_memberships.values_list("group_id", flat=True)
        visible_questions = visible_questions.filter(group_id__in=group_ids)
    questions = visible_questions.select_related("group", "author").annotate(
        answer_count=Count("answers", distinct=True)
    ).order_by("-updated_at")
    if form.is_valid():
        keyword = form.cleaned_data.get("keyword")
        knowledge_point = form.cleaned_data.get("knowledge_point")
        status = form.cleaned_data.get("status")
        if keyword:
            questions = questions.filter(Q(title__icontains=keyword) | Q(content__icontains=keyword))
        if knowledge_point:
            questions = questions.filter(knowledge_point__icontains=knowledge_point)
        if status:
            questions = questions.filter(status=status)
    context = {
        "questions": questions,
        "form": form,
        "total_count": visible_questions.count(),
        "pending_count": visible_questions.filter(status=Question.Status.PENDING).count(),
    }

    context["knowledge_points"] = (
        visible_questions.exclude(knowledge_point="")
        .values_list("knowledge_point", flat=True)
        .distinct()
    )
    return render(request, "questions/list.html", context)


@login_required
def question_detail(request, pk):
    question = get_object_or_404(Question.objects.select_related("group", "author"), pk=pk)
    if not can_view_question(request.user, question):
        raise PermissionDenied
    answers = question.answers.select_related("author").order_by("-is_accepted", "-like_count", "created_at")
    # 获取当前登录用户点赞过的所有回答 ID，用于前端渲染红心/灰心
    liked_answer_ids = list(request.user.answer_likes.values_list('answer_id', flat=True))
    return render(
        request,
        "questions/detail.html",
        {
            "question": question,
            # 将点赞过的回答 ID 列表传递给模板
            "liked_answer_ids": liked_answer_ids,
            "answers": answers,
            "can_answer": is_group_member(request.user, question.group)
            and question.status == Question.Status.PENDING,
            "can_accept": can_accept_answer(request.user, question),
        },
    )


@login_required
def question_create(request):
    """发布问题。TODO: 校验用户是否真的是所选小组成员。"""
    form = QuestionForm(
        request.POST or None,
        user=request.user,
        initial={"group": request.GET.get("group")} if request.method == "GET" else None,
    )
    if request.method == "POST" and form.is_valid():
        question = form.save(commit=False)
        if not is_group_member(request.user, question.group):
            raise PermissionDenied
        question.author = request.user
        question.save()
        messages.success(request, "问题发布成功。")
        return redirect("questions:detail", pk=question.pk)
    return render(request, "questions/form.html", {
        "form": form,
        "title": "发布问题",
        "has_groups": form.fields["group"].queryset.exists(),
    })


@login_required
def question_edit(request, pk):
    question = get_object_or_404(Question, pk=pk)
    if question.author != request.user:
        raise PermissionDenied
    form = QuestionForm(request.POST or None, instance=question, user=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "问题修改成功。")
        return redirect("questions:detail", pk=question.pk)
    return render(request, "questions/form.html", {"form": form, "title": "编辑问题"})


@login_required
def question_delete(request, pk):
    question = get_object_or_404(Question, pk=pk)
    if question.author != request.user:
        raise PermissionDenied
    if request.method == "POST":
        question.delete()
        messages.success(request, "问题已删除。")
        return redirect("questions:list")
    return render(request, "questions/confirm_delete.html", {"question": question})


@login_required
@require_POST
def accept_answer(request, pk, answer_pk):
    """采纳最佳答案并完成任务状态流转。

    规则：
    1. 只有提问者可以采纳。
    2. 问题必须仍为待解决。
    3. 答案必须属于该问题。
    4. 事务内清除旧答案采纳标记，再更新状态。
    """
    with transaction.atomic():
        question = get_object_or_404(Question.objects.select_for_update(), pk=pk)
        if not is_question_author(request.user, question):
            raise PermissionDenied
        if not can_accept_answer(request.user, question):
            messages.error(request, "该问题已经解决，不能重复采纳。")
            return redirect("questions:detail", pk=pk)
        answer = get_object_or_404(Answer, pk=answer_pk, question=question)
        question.answers.filter(is_accepted=True).update(is_accepted=False, accepted_at=None)
        answer.is_accepted = True
        answer.accepted_at = timezone.now()
        answer.save(update_fields=["is_accepted", "accepted_at"])
        question.status = Question.Status.RESOLVED
        question.save(update_fields=["status", "updated_at"])
    messages.success(request, "已采纳最佳答案。")
    return redirect("questions:detail", pk=pk)

# Create your views here.
