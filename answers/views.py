from django.shortcuts import render

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from common.permissions import is_group_member

from questions.models import Question
from .forms import AnswerForm
from .models import Answer, AnswerLike


@login_required
def answer_create(request, question_pk):
    """提交回答，只有对应小组成员可以回答待解决问题。"""
    question = get_object_or_404(Question, pk=question_pk)
    if not is_group_member(request.user, question.group):
        raise PermissionDenied
    if question.status != Question.Status.PENDING:
        messages.error(request, "该问题已解决，不能继续回答。")
        return redirect("questions:detail", pk=question.pk)
    form = AnswerForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        answer = form.save(commit=False)
        answer.question = question
        answer.author = request.user
        answer.save()
        messages.success(request, "回答提交成功。")
        return redirect("questions:detail", pk=question.pk)
    return render(request, "answers/form.html", {"form": form, "question": question})


@login_required
def answer_edit(request, pk):
    answer = get_object_or_404(Answer, pk=pk)
    if answer.author != request.user:
        raise PermissionDenied
    form = AnswerForm(request.POST or None, instance=answer)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "回答修改成功。")
        return redirect("questions:detail", pk=answer.question_id)
    return render(request, "answers/form.html", {"form": form, "question": answer.question})


@login_required
def answer_delete(request, pk):
    answer = get_object_or_404(Answer, pk=pk)
    if answer.author != request.user:
        raise PermissionDenied
    if answer.is_accepted:
        messages.error(request, "最佳答案不能删除。")
        return redirect("questions:detail", pk=answer.question_id)
    if request.method == "POST":
        question_pk = answer.question_id
        answer.delete()
        messages.success(request, "回答已删除。")
        return redirect("questions:detail", pk=question_pk)
    return render(request, "answers/confirm_delete.html", {"answer": answer})


@login_required
@require_POST
def answer_like(request, pk):
    """点赞或取消点赞，并同步冗余的 like_count。"""
    with transaction.atomic():
        answer = get_object_or_404(Answer.objects.select_for_update(), pk=pk)
        if not is_group_member(request.user, answer.question.group):
            raise PermissionDenied
        like, created = AnswerLike.objects.get_or_create(answer=answer, user=request.user)
        if created:
            Answer.objects.filter(pk=answer.pk).update(like_count=F("like_count") + 1)
        else:
            like.delete()
            Answer.objects.filter(pk=answer.pk, like_count__gt=0).update(like_count=F("like_count") - 1)
    return redirect("questions:detail", pk=answer.question_id)

# Create your views here.
