from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST, require_http_methods

from answers.models import Answer
from common.permissions import (
    can_accept_answer,
    can_view_question,
    is_group_member,
    is_question_author,
    is_teacher,
)
from study_groups.models import StudyGroup

from .forms import QuestionForm, QuestionSearchForm
from .models import Question

# 每页显示的问题数，与看板的分页保持一致。
QUESTIONS_PER_PAGE = 10


def _can_publish_in_group(user, group):
    """发布/迁移问题的权限口径。

    教师可以发布到任意小组，学生只能发布到自己已加入的小组。
    表单的小组下拉使用同一规则（见 questions.forms.visible_groups），
    避免出现“表单能选、提交又被拒绝”的不一致。
    """
    if group is None:
        return False
    return is_teacher(user) or is_group_member(user, group)


@login_required
def question_list(request):
    """问题列表与多条件检索（关键字 / 小组 / 知识点 / 状态）。

    检索结果按最近更新排序并分页；统计值基于当前用户可见的全部问题，
    不受本次筛选条件影响。
    """
    form = QuestionSearchForm(request.GET, user=request.user)

    # 根据用户身份限制可查看的问题：教师看全部，学生只看自己所在小组。
    visible_questions = Question.objects.all()
    if not is_teacher(request.user):
        group_ids = request.user.group_memberships.values_list("group_id", flat=True)
        visible_questions = visible_questions.filter(group_id__in=group_ids)

    # 用一次聚合拿到总数和待解决数，替代两次独立的 count() 查询。
    stats = visible_questions.aggregate(
        total_count=Count("pk"),
        pending_count=Count("pk", filter=Q(status=Question.Status.PENDING)),
    )

    # 预取关联对象，避免模板访问 group/author 时逐行查库。
    questions = (
        visible_questions.select_related("group", "author")
        .annotate(answer_count=Count("answers", distinct=True))
        .order_by("-updated_at")
    )

    # 关键字、小组、知识点和状态筛选。
    if form.is_valid():
        keyword = form.cleaned_data["keyword"]
        group_id = form.cleaned_data["group"]
        knowledge_point = form.cleaned_data["knowledge_point"]
        status = form.cleaned_data["status"]

        if keyword:
            questions = questions.filter(
                Q(title__icontains=keyword)
                | Q(content__icontains=keyword)
                | Q(knowledge_point__icontains=keyword)
            )

        if group_id:
            questions = questions.filter(group_id=group_id)

        if knowledge_point:
            questions = questions.filter(
                knowledge_point__icontains=knowledge_point
            )

        if status:
            questions = questions.filter(status=status)

    # Paginator.get_page() 自动处理非数字页码和越界页码。
    paginator = Paginator(questions, QUESTIONS_PER_PAGE)
    page_obj = paginator.get_page(request.GET.get("page"))

    # 分页链接上保留已有筛选条件。
    query_params = request.GET.copy()
    query_params.pop("page", None)
    query_string = query_params.urlencode()

    # 当前可见问题中已有的知识点（不受筛选影响），供下拉框使用。
    knowledge_points = (
        visible_questions.exclude(knowledge_point="")
        .values_list("knowledge_point", flat=True)
        .distinct()
        .order_by("knowledge_point")
    )

    context = {
        "questions": page_obj.object_list,
        "page_obj": page_obj,
        "query_string": query_string,
        "form": form,
        "total_count": stats["total_count"],
        "pending_count": stats["pending_count"],
        "result_count": paginator.count,
        "knowledge_points": knowledge_points,
    }
    return render(request, "questions/list.html", context)


@login_required
def question_detail(request, pk):
    """查看问题详情和回答。"""
    question = get_object_or_404(
        Question.objects.select_related("group", "author"),
        pk=pk,
    )
    if not can_view_question(request.user, question):
        raise PermissionDenied

    answers = list(
        question.answers.select_related("author").order_by(
            "-is_accepted",
            "-like_count",
            "created_at",
        )
    )

    # 当前登录用户点赞过的回答 ID，用于前端渲染红心/灰心。
    liked_answer_ids = list(
        request.user.answer_likes.values_list("answer_id", flat=True)
    )

    return render(
        request,
        "questions/detail.html",
        {
            "question": question,
            "liked_answer_ids": liked_answer_ids,
            "answers": answers,
            "answer_count": len(answers),
            "can_answer": is_group_member(request.user, question.group),
            "can_accept": can_accept_answer(request.user, question),
        },
    )


@login_required
def question_create(request):
    """发布新问题。"""
    # 从小组详情页跳转过来时带上 ?group=<pk>，自动预选该小组。
    initial = {}
    group_pk = (request.GET.get("group") or "").strip()
    if group_pk.isdigit():
        candidate = StudyGroup.objects.filter(pk=int(group_pk)).first()
        if candidate and _can_publish_in_group(request.user, candidate):
            initial["group"] = candidate.pk

    # request.POST 为空 QueryDict 时布尔值为 False，不能用 `or None`。
    form = QuestionForm(
        request.POST if request.method == "POST" else None,
        user=request.user,
        initial=initial,
    )

    if request.method == "POST" and form.is_valid():
        question = form.save(commit=False)

        # 再次检查用户是否有权在该小组发布问题（防止构造 POST 越权）。
        if not _can_publish_in_group(request.user, question.group):
            raise PermissionDenied

        question.author = request.user
        question.save()
        messages.success(request, "问题发布成功。")
        return redirect("questions:detail", pk=question.pk)

    return render(
        request,
        "questions/form.html",
        {
            "form": form,
            "title": "发布问题",
            "has_groups": form.fields["group"].queryset.exists(),
        },
    )


@login_required
def question_edit(request, pk):
    """编辑自己发布的问题。"""
    question = get_object_or_404(Question, pk=pk)
    if question.author != request.user:
        raise PermissionDenied

    form = QuestionForm(
        request.POST if request.method == "POST" else None,
        instance=question,
        user=request.user,
    )

    if request.method == "POST" and form.is_valid():
        # 防止编辑时将问题转移到自己无权发布的小组。
        if not _can_publish_in_group(request.user, form.cleaned_data["group"]):
            raise PermissionDenied

        form.save()
        messages.success(request, "问题修改成功。")
        return redirect("questions:detail", pk=question.pk)

    return render(
        request,
        "questions/form.html",
        {
            "form": form,
            "title": "编辑问题",
            "has_groups": form.fields["group"].queryset.exists(),
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def question_delete(request, pk):
    """删除自己发布的问题。"""
    question = get_object_or_404(Question, pk=pk)
    if question.author != request.user:
        raise PermissionDenied

    if request.method == "POST":
        question.delete()
        messages.success(request, "问题已删除。")
        return redirect("questions:list")

    return render(
        request,
        "questions/confirm_delete.html",
        {"question": question},
    )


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
