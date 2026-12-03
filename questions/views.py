from django.shortcuts import render

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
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
    questions = Question.objects.select_related("group", "author").all()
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
    return render(request, "questions/list.html", {"questions": questions, "form": form})


@login_required
def question_detail(request, pk):
    question = get_object_or_404(Question.objects.select_related("group", "author"), pk=pk)
    answers = question.answers.select_related("author").order_by("-is_accepted", "-like_count", "created_at")
    return render(request, "questions/detail.html", {"question": question, "answers": answers})


@login_required
def question_create(request):
    """发布问题。TODO: 校验用户是否真的是所选小组成员。"""
    form = QuestionForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        question = form.save(commit=False)
        question.author = request.user
        question.save()
        messages.success(request, "问题发布成功。")
        return redirect("questions:detail", pk=question.pk)
    return render(request, "questions/form.html", {"form": form, "title": "发布问题"})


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
        if question.author_id != request.user.id:
            raise PermissionDenied
        if question.status != Question.Status.PENDING:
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
