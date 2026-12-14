import csv
from datetime import timedelta

from django.contrib import messages
from django.db.models import Count, F, IntegerField, Min, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce, Lower, Replace
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from accounts.models import UserProfile
from common.permissions import teacher_required
from questions.models import Question
from answers.models import Answer
from study_groups.models import GroupMember, StudyGroup

# 归一化知识点时需要剔除的空白字符（含制表符与全角空格）。
KNOWLEDGE_POINT_BLANKS = (" ", "\t", "\n", "\r", "\u3000")


def _knowledge_point_without_blanks():
    """剔除知识点中的全部空白字符，保留原始大小写。

    归一化分组与展示名共用这一条表达式，避免出现"分组已经合并、展示名
    却仍残留制表符/换行/回车/全角空格"的口径不一致。
    """
    expression = F("knowledge_point")
    for blank in KNOWLEDGE_POINT_BLANKS:
        expression = Replace(expression, Value(blank), Value(""))
    return expression


def _normalized_knowledge_point():
    """知识点归一化表达式：剔除全部空白字符后统一小写。

    仅用 Lower(Trim(...)) 只能处理首尾空格，无法合并"Python 基础"与
    "Python基础"，因此这里逐个剔除空白字符，再统一大小写。
    """
    return Lower(_knowledge_point_without_blanks())


def _resolve_group_filter(request):
    """解析并校验 ?group= 参数，页面与 CSV 导出共用同一套逻辑。

    返回 status 为 none / valid / invalid 的字典。非法或不存在的小组
    统一标记为 invalid，由调用方收窄成空结果，避免静默回退到全部数据。
    """
    raw_value = (request.GET.get("group") or "").strip()
    if not raw_value:
        return {"status": "none", "group_id": None, "message": None}

    try:
        group_id = int(raw_value)
    except (TypeError, ValueError):
        return {
            "status": "invalid",
            "group_id": None,
            "message": "筛选参数无效，本次未展示任何小组数据，请重新选择学习小组。",
        }

    if not StudyGroup.objects.filter(pk=group_id).exists():
        return {
            "status": "invalid",
            "group_id": None,
            "message": "所选学习小组不存在或已被删除，请重新选择学习小组。",
        }

    return {"status": "valid", "group_id": group_id, "message": None}


def _apply_group_scope(queryset, group_filter):
    """按校验后的筛选结果收窄查询集；非法参数返回空集而不是全部数据。"""
    if group_filter["status"] == "invalid":
        return queryset.none()
    if group_filter["group_id"] is not None:
        return queryset.filter(group_id=group_filter["group_id"])
    return queryset


# Excel / LibreOffice 会把这些字符开头的单元格当作公式执行。
CSV_FORMULA_MARKERS = ("=", "+", "-", "@")
# 公式标记前若存在这些字符，部分表格软件仍会解析成公式，因此先跳过再判断。
CSV_LEADING_IGNORED = " \t\r\n\v\f\u3000\ufeff"


def _sanitize_csv_text(value):
    """防止 CSV 公式注入：对可能被当成公式的文本前置单引号。

    只处理来自用户输入的文本列。数字、日期等由调用方以原生类型写入，
    不经过本函数，因此回答数、创建时间和导出时间不会被改写。
    """
    if value is None:
        return ""
    text = str(value)
    if text.lstrip(CSV_LEADING_IGNORED)[:1] in CSV_FORMULA_MARKERS:
        return "'" + text
    return text


def _question_status_label(question):
    """CSV「问题状态」列的中文文案。

    取值来自 questions.models.Question.Status 这个 TextChoices：
    PENDING = "pending" / "待解决"，RESOLVED = "resolved" / "已解决"。
    这里先按常量把数据库里的原始字符串还原成枚举，再取常量自带的 label，
    因此不硬编码数据库取值，模型改了文案或取值时这里会自动跟随。
    """
    try:
        return Question.Status(question.status).label
    except ValueError:
        # 理论上不会出现；若历史数据存在枚举外的取值，退回模型自带的展示方法。
        return question.get_status_display()


def _group_activity_ranking():
    """全部小组模式：按小组统计提问数与回答数，零活动小组不展示。

    提问数与回答数分别通过相关子查询聚合，再按小组 ID 合并，
    避免同时 JOIN Question 与 Answer 造成重复计数。
    """
    question_counts = (
        Question.objects.filter(group_id=OuterRef("pk"))
        .order_by()
        .values("group_id")
        .annotate(count=Count("id"))
        .values("count")[:1]
    )
    answer_counts = (
        Answer.objects.filter(question__group_id=OuterRef("pk"))
        .order_by()
        .values("question__group_id")
        .annotate(count=Count("id"))
        .values("count")[:1]
    )
    rows = (
        StudyGroup.objects.all()
        .annotate(
            question_count=Coalesce(
                Subquery(question_counts, output_field=IntegerField()), Value(0)
            ),
            answer_count=Coalesce(
                Subquery(answer_counts, output_field=IntegerField()), Value(0)
            ),
        )
        .filter(Q(question_count__gt=0) | Q(answer_count__gt=0))
        .annotate(total_count=F("question_count") + F("answer_count"))
        .order_by("-total_count", "-answer_count", "-question_count", "id")
    )
    return [
        {
            "type": "group",
            "id": group.pk,
            "name": group.title,
            "question_count": group.question_count,
            "answer_count": group.answer_count,
            "total_count": group.total_count,
        }
        for group in rows
    ]


def _student_activity_ranking(group_id):
    """指定小组模式：按当前有效学生成员统计提问与回答，零活动不展示。

    以 GroupMember 为基础集，因此可以包含有回答但没有提问的学生；
    管理员通过 is_superuser 明确排除，组长身份 owner 不影响学生身份判断。
    """
    members = GroupMember.objects.filter(
        group_id=group_id,
        user__profile__role=UserProfile.Role.STUDENT,
        user__is_superuser=False,
    ).select_related("user", "user__profile")
    question_counts = (
        Question.objects.filter(group_id=group_id, author_id=OuterRef("user_id"))
        .order_by()
        .values("author_id")
        .annotate(count=Count("id"))
        .values("count")[:1]
    )
    answer_counts = (
        Answer.objects.filter(
            question__group_id=group_id, author_id=OuterRef("user_id")
        )
        .order_by()
        .values("author_id")
        .annotate(count=Count("id"))
        .values("count")[:1]
    )
    rows = (
        members.annotate(
            question_count=Coalesce(
                Subquery(question_counts, output_field=IntegerField()), Value(0)
            ),
            answer_count=Coalesce(
                Subquery(answer_counts, output_field=IntegerField()), Value(0)
            ),
        )
        .filter(Q(question_count__gt=0) | Q(answer_count__gt=0))
        .annotate(total_count=F("question_count") + F("answer_count"))
        .order_by("-total_count", "-answer_count", "-question_count", "user_id")
    )
    return [
        {
            "type": "student",
            "id": member.user_id,
            "name": member.user.get_username(),
            "question_count": member.question_count,
            "answer_count": member.answer_count,
            "total_count": member.total_count,
        }
        for member in rows
    ]


@teacher_required
def teacher_dashboard(request):
    """教师数据看板：支持按学习小组筛选、知识点统计和 CSV 导出。"""
    groups = StudyGroup.objects.order_by("title")
    group_filter = _resolve_group_filter(request)
    selected_group_id = (
        str(group_filter["group_id"]) if group_filter["group_id"] is not None else ""
    )

    unresolved = _apply_group_scope(
        Question.objects.filter(status=Question.Status.PENDING).select_related(
            "group", "author"
        ),
        group_filter,
    )

    # CSV 导出与页面统计共用同一套小组筛选条件（group_filter），
    # 但导出范围是当前筛选下的全部问题，页面统计仍只针对待解决问题。
    if request.GET.get("export") == "csv":
        exported_at = timezone.localtime()
        # 导出时间与创建时间统一到分钟精度（方案二），秒不再展示。
        export_time = exported_at.strftime("%Y-%m-%d %H:%M")
        filename_time = exported_at.strftime("%Y%m%d_%H%M%S")
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = (
            f'attachment; filename="teacher_dashboard_questions_{filename_time}.csv"'
        )
        response.write("\ufeff")
        csv_writer = csv.writer(response)
        csv_writer.writerow([
            "问题标题", "学习小组", "提问人", "知识点",
            "回答数", "问题状态", "创建时间", "导出时间",
        ])
        # 导出范围是"当前筛选下的全部问题"：待解决与已解决都要包含，
        # 因此这里不再以 unresolved（仅 PENDING）为数据源。
        # 小组筛选仍走同一个 _apply_group_scope，非法参数同样返回空集。
        export_questions = _apply_group_scope(
            Question.objects.select_related("group", "author"),
            group_filter,
        ).annotate(answer_count=Count("answers")).order_by("-created_at")
        for question in export_questions:
            csv_writer.writerow([
                # 前四列来自用户输入，需防公式注入；后四列是程序生成的文案、数字与日期。
                _sanitize_csv_text(question.title),
                _sanitize_csv_text(question.group.title),
                _sanitize_csv_text(question.author.get_username()),
                _sanitize_csv_text(question.knowledge_point or "未填写"),
                question.answer_count,
                _question_status_label(question),
                timezone.localtime(question.created_at).strftime("%Y-%m-%d %H:%M"),
                export_time,
            ])
        return response

    # 非法筛选在页面上明确提示；CSV 分支已提前返回，提示不会残留到下一页。
    if group_filter["message"]:
        messages.error(request, group_filter["message"])

    unresolved_count = unresolved.count()

    # 本周新增问题与超时提醒都依赖当前本地日期。
    today = timezone.localdate()

    # Remind teachers about pending questions that have no answers for over 24 hours.
    overdue_cutoff = timezone.now() - timedelta(hours=24)
    overdue_questions_queryset = _apply_group_scope(
        Question.objects.filter(
            status=Question.Status.PENDING,
            answers__isnull=True,
            created_at__lt=overdue_cutoff,
        )
        .select_related("group", "author")
        .order_by("created_at"),
        group_filter,
    )
    overdue_count = overdue_questions_queryset.count()
    overdue_questions = overdue_questions_queryset[:10]

    # 当前筛选范围内的已解决问题数
    resolved = _apply_group_scope(
        Question.objects.filter(status=Question.Status.RESOLVED), group_filter
    )

    resolved_count = resolved.count()

    # 本周新增问题：以周一为起始的自然周，范围为本周一 00:00 至今天（含今天）。
    # today 由 timezone.localdate() 取得，跟随 Asia/Shanghai 时区。
    week_start = today - timedelta(days=today.weekday())
    weekly_new_questions = _apply_group_scope(
        Question.objects.filter(
            created_at__date__gte=week_start,
            created_at__date__lte=today,
        ),
        group_filter,
    )
    weekly_new_count = weekly_new_questions.count()

    # 当前筛选范围内的全部问题：作为累计回答数与解决率的统计范围。
    scoped_questions = _apply_group_scope(Question.objects.all(), group_filter)
    total_question_count = scoped_questions.count()
    # 直接对 Answer 表计数，只经一层外键收窄，不关联点赞表，避免重复计数。
    total_answer_count = Answer.objects.filter(question__in=scoped_questions).count()
    # 解决率只以 Question.status 为依据；异常状态计入分母但不计入分子。
    status_counts = scoped_questions.aggregate(
        resolved=Count("id", filter=Q(status=Question.Status.RESOLVED))
    )
    resolution_rate = (
        round(status_counts["resolved"] * 100.0 / total_question_count, 1)
        if total_question_count
        else 0.0
    )

    # 活跃度排名：全部小组按小组统计，指定小组按当前有效学生成员统计。
    # 非法筛选保持空列表，不因排名区域退化成全量数据。
    if group_filter["status"] == "valid":
        activity_mode = "student"
        activity_rank = _student_activity_ranking(group_filter["group_id"])
    elif group_filter["status"] == "invalid":
        activity_mode = "group"
        activity_rank = []
    else:
        activity_mode = "group"
        activity_rank = _group_activity_ranking()

    # 问题互动热度 Top 10：当前筛选范围内的全部问题，含已解决与未解决。
    # 点赞只取 Answer.like_count，不 JOIN AnswerLike，避免重复计数。
    hot_questions = (
        scoped_questions.select_related("group", "author")
        .annotate(
            answer_count=Count("answers", distinct=True),
            answer_like_count=Coalesce(
                Sum("answers__like_count"),
                Value(0),
                output_field=IntegerField(),
            ),
        )
        .order_by("-answer_like_count", "-answer_count", "-created_at", "id")[:10]
    )

    # 当前待解决问题涉及的知识点数量（与下方分布图使用同一归一化口径）
    knowledge_point_expression = _normalized_knowledge_point()
    knowledge_point_count = (
        unresolved.annotate(normalized_point=knowledge_point_expression)
        .exclude(normalized_point="")
        .values("normalized_point")
        .distinct()
        .count()
    )

    # 当前待解决问题的回答总数
    unresolved_answer_count = Answer.objects.filter(
        question__in=unresolved
    ).count()

    top_five = (
        unresolved.annotate(
            answer_count=Count("answers", distinct=True),
            answer_like_count=Coalesce(
                Sum("answers__like_count"),
                Value(0),
                output_field=IntegerField(),
            ),
        )
        .order_by(
            "-answer_like_count",
            "-answer_count",
            "-created_at",
        )[:5]
    )

    # 归一化后再分组：大小写、首尾空格与内部空格不同的写法归为同一知识点。
    # 展示名与分组共用同一条空白剔除表达式（不转小写），因此不会残留空白字符。
    knowledge_rows = (
        unresolved.annotate(normalized_point=knowledge_point_expression)
        .exclude(normalized_point="")
        .values("normalized_point")
        .annotate(
            question_count=Count("id"),
            display_point=Min(_knowledge_point_without_blanks()),
        )
        .order_by("-question_count", "normalized_point")[:10]
    )
    knowledge_stats = [
        {
            "knowledge_point": row["display_point"],
            "question_count": row["question_count"],
        }
        for row in knowledge_rows
    ]
    max_knowledge_count = max(
        (item["question_count"] for item in knowledge_stats), default=0
    )
    for item in knowledge_stats:
        item["bar_width"] = round(
            item["question_count"] / max_knowledge_count * 100
        ) if max_knowledge_count else 0

    return render(
        request,
        "dashboard/teacher_dashboard.html",
        {
            "groups": groups,
            "selected_group_id": selected_group_id,
            "unresolved_count": unresolved_count,
            "weekly_new_count": weekly_new_count,
            "total_answer_count": total_answer_count,
            "resolution_rate": resolution_rate,
            "total_question_count": total_question_count,
            # 以下旧键保留，避免破坏既有测试与其它依赖。
            "resolved_count": resolved_count,
            "knowledge_point_count": knowledge_point_count,
            "unresolved_answer_count": unresolved_answer_count,
            "top_five": top_five,
            "knowledge_stats": knowledge_stats,
            "activity_mode": activity_mode,
            "activity_rank": activity_rank,
            "hot_questions": hot_questions,
            "overdue_count": overdue_count,
            "overdue_questions": overdue_questions,
        },
    )
