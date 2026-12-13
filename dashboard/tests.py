import csv
import io
import re
from datetime import date, datetime, time, timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import UserProfile
from answers.models import Answer, AnswerLike
from questions.models import Question
from study_groups.models import GroupMember, StudyGroup


class TeacherDashboardTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            username="teacher", password="StrongPass123"
        )
        self.teacher.profile.role = UserProfile.Role.TEACHER
        self.teacher.profile.save()

        self.student = User.objects.create_user(
            username="student", password="StrongPass123"
        )
        self.group_a = StudyGroup.objects.create(
            title="Python学习组", creator=self.student, max_num=10
        )
        self.group_b = StudyGroup.objects.create(
            title="数据库学习组", creator=self.student, max_num=10
        )

        self.question_a = Question.objects.create(
            group=self.group_a,
            author=self.student,
            title="Python循环问题",
            knowledge_point="Python循环",
            content="循环语句如何使用？",
        )
        self.question_b = Question.objects.create(
            group=self.group_a,
            author=self.student,
            title="Python函数问题",
            knowledge_point="Python函数",
            content="函数如何定义？",
        )
        self.question_c = Question.objects.create(
            group=self.group_b,
            author=self.student,
            title="数据库索引问题",
            knowledge_point="数据库索引",
            content="索引有什么作用？",
        )
        self.resolved_question = Question.objects.create(
            group=self.group_b,
            author=self.student,
            title="已解决问题",
            knowledge_point="Python循环",
            content="该问题已经解决。",
            status=Question.Status.RESOLVED,
        )
        Answer.objects.create(
            question=self.question_a, author=self.student, content="回答一"
        )
        Answer.objects.create(
            question=self.question_a, author=self.student, content="回答二"
        )
        Answer.objects.create(
            question=self.question_b, author=self.student, content="回答三"
        )

        self.url = reverse("dashboard:teacher")

    def test_student_cannot_access_dashboard(self):
        self.client.force_login(self.student)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 403)

    def test_teacher_sees_unresolved_count_and_top_five(self):
        self.client.force_login(self.teacher)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["unresolved_count"], 3)
        self.assertEqual(response.context["top_five"][0], self.question_a)
        self.assertEqual(response.context["top_five"][0].answer_count, 2)

    def test_group_filter_limits_dashboard_statistics(self):
        self.client.force_login(self.teacher)
        response = self.client.get(self.url, {"group": self.group_a.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["unresolved_count"], 2)
        self.assertEqual(
            {item["knowledge_point"] for item in response.context["knowledge_stats"]},
            {"Python循环", "Python函数"},
        )

    def test_resolved_questions_are_excluded_from_statistics(self):
        self.client.force_login(self.teacher)
        response = self.client.get(self.url)
        knowledge_points = {
            item["knowledge_point"] for item in response.context["knowledge_stats"]
        }
        self.assertNotIn("已解决问题", knowledge_points)
        self.assertEqual(response.context["unresolved_count"], 3)

    def test_csv_export_contains_filtered_unresolved_questions(self):
        self.client.force_login(self.teacher)
        response = self.client.get(
            self.url, {"group": self.group_a.pk, "export": "csv"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        self.assertIn("attachment;", response["Content-Disposition"])

        content = response.content.decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(content)))
        self.assertEqual(rows[0][0], "问题标题")
        exported_titles = {row[0] for row in rows[1:]}
        self.assertEqual(exported_titles, {"Python循环问题", "Python函数问题"})
        self.assertNotIn("数据库索引问题", exported_titles)
        self.assertNotIn("已解决问题", exported_titles)

    def test_empty_dashboard_displays_empty_state(self):
        Question.objects.filter(status=Question.Status.PENDING).delete()
        self.client.force_login(self.teacher)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["unresolved_count"], 0)
        self.assertContains(response, "暂无未解决问题。")

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)

    def test_top_five_ranks_by_total_answer_likes(self):
        Answer.objects.filter(question=self.question_a).update(like_count=2)
        Answer.objects.filter(question=self.question_b).update(like_count=5)

        self.client.force_login(self.teacher)
        response = self.client.get(self.url)

        ranked = list(response.context["top_five"])
        self.assertEqual(ranked[0].pk, self.question_b.pk)
        self.assertEqual(ranked[0].answer_like_count, 5)
        self.assertEqual(ranked[1].pk, self.question_a.pk)
        self.assertEqual(ranked[1].answer_like_count, 4)

    def test_top_five_uses_answer_count_when_likes_are_equal(self):
        Answer.objects.filter(question=self.question_a).update(like_count=2)
        Answer.objects.filter(question=self.question_b).update(like_count=4)

        self.client.force_login(self.teacher)
        response = self.client.get(self.url)

        ranked = list(response.context["top_five"])
        self.assertEqual(ranked[0].pk, self.question_a.pk)
        self.assertEqual(ranked[0].answer_like_count, 4)
        self.assertEqual(ranked[0].answer_count, 2)
        self.assertEqual(ranked[1].pk, self.question_b.pk)
        self.assertEqual(ranked[1].answer_like_count, 4)
        self.assertEqual(ranked[1].answer_count, 1)

    def test_top_five_includes_questions_without_answers_but_excludes_resolved(self):
        self.client.force_login(self.teacher)
        response = self.client.get(self.url)

        ranked = list(response.context["top_five"])
        question_c = next(
            question for question in ranked
            if question.pk == self.question_c.pk
        )

        self.assertEqual(question_c.answer_count, 0)
        self.assertEqual(question_c.answer_like_count, 0)
        self.assertNotIn(
            self.resolved_question.pk,
            [question.pk for question in ranked],
        )

    def test_csv_export_includes_timestamp_in_filename_and_content(self):
        self.client.force_login(self.teacher)
        response = self.client.get(self.url, {"export": "csv"})

        self.assertEqual(response.status_code, 200)
        self.assertRegex(
            response["Content-Disposition"],
            r'teacher_dashboard_questions_\d{8}_\d{6}\.csv',
        )
        rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
        self.assertEqual(rows[0][-1], "导出时间")
        self.assertEqual(len(rows[1]), 7)
        self.assertTrue(rows[1][-1])

    def test_overdue_reminder_only_includes_unanswered_pending_questions(self):
        old_time = timezone.now() - timedelta(hours=25)
        Question.objects.filter(
            pk__in=[self.question_a.pk, self.question_c.pk, self.resolved_question.pk]
        ).update(created_at=old_time)

        self.client.force_login(self.teacher)
        response = self.client.get(self.url)

        self.assertEqual(response.context["overdue_count"], 1)
        overdue_ids = [question.pk for question in response.context["overdue_questions"]]
        self.assertEqual(overdue_ids, [self.question_c.pk])

    def test_overdue_reminder_respects_group_filter(self):
        Question.objects.filter(pk=self.question_c.pk).update(
            created_at=timezone.now() - timedelta(hours=26)
        )

        self.client.force_login(self.teacher)
        response = self.client.get(self.url, {"group": self.group_a.pk})

        self.assertEqual(response.context["overdue_count"], 0)
        self.assertContains(response, "没有超过 24 小时仍未回答的问题")

    # ------------------------------------------------------------------
    # 回归：?group= 参数校验
    # ------------------------------------------------------------------

    def test_invalid_group_param_does_not_500(self):
        self.client.force_login(self.teacher)
        response = self.client.get(self.url, {"group": "abc"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["unresolved_count"], 0)
        self.assertContains(response, "筛选参数无效")

    def test_invalid_group_param_does_not_widen_scope(self):
        """非法参数不能静默退化成"全部数据"，否则用户会误以为筛选成功。"""
        self.client.force_login(self.teacher)
        response = self.client.get(self.url, {"group": "abc"})

        # setUp 中共有 3 个待解决问题，非法筛选必须一条都不返回
        self.assertEqual(response.context["unresolved_count"], 0)
        self.assertEqual(response.context["resolved_count"], 0)
        self.assertEqual(response.context["unresolved_answer_count"], 0)
        self.assertEqual(response.context["overdue_count"], 0)
        self.assertEqual(list(response.context["top_five"]), [])
        self.assertEqual(response.context["knowledge_stats"], [])

    def test_nonexistent_group_id_is_handled(self):
        self.client.force_login(self.teacher)
        response = self.client.get(self.url, {"group": "999999"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["unresolved_count"], 0)
        # 无效筛选不得让下拉框看起来像"筛选成功"
        self.assertEqual(response.context["selected_group_id"], "")
        self.assertContains(response, "不存在")

    def test_csv_with_invalid_group_param_does_not_500(self):
        self.client.force_login(self.teacher)
        response = self.client.get(self.url, {"group": "abc", "export": "csv"})

        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
        # 只保留表头，不导出任何问题，也不扩大到全部数据
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], "问题标题")

    def test_valid_group_filter_behaviour_unchanged(self):
        self.client.force_login(self.teacher)
        response = self.client.get(self.url, {"group": str(self.group_a.pk)})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["unresolved_count"], 2)
        self.assertEqual(response.context["selected_group_id"], str(self.group_a.pk))

    # ------------------------------------------------------------------
    # 回归：知识点归一化
    # ------------------------------------------------------------------

    def _add_question(self, knowledge_point, title):
        return Question.objects.create(
            group=self.group_a,
            author=self.student,
            title=title,
            knowledge_point=knowledge_point,
            content="用于归一化回归测试。",
        )

    def test_knowledge_point_variants_are_merged(self):
        # setUp 中已有 question_a 的知识点为 "Python循环"
        self._add_question("python循环", "全小写写法")
        self._add_question("Python 循环", "内部空格写法")
        self._add_question("  Python循环  ", "首尾空格写法")

        self.client.force_login(self.teacher)
        response = self.client.get(self.url)

        stats = response.context["knowledge_stats"]
        merged = [item for item in stats if item["question_count"] == 4]
        self.assertEqual(len(merged), 1, f"四种写法应合并为一个知识点，实际: {stats}")

        label = merged[0]["knowledge_point"]
        self.assertEqual(label, label.strip(), "展示名不应带首尾空格")
        self.assertEqual(re.sub(r"\s+", "", label).lower(), "python循环")

    def test_blank_knowledge_points_are_excluded(self):
        self._add_question("", "空字符串知识点")
        self._add_question("   ", "纯空格知识点")
        self._add_question("\u3000\t", "全角空格知识点")

        self.client.force_login(self.teacher)
        response = self.client.get(self.url)

        stats = response.context["knowledge_stats"]
        self.assertTrue(
            all(item["knowledge_point"].strip() for item in stats),
            f"空白知识点不应出现在分布中，实际: {stats}",
        )
        # 空白知识点既不进分布，也不进卡片计数
        self.assertEqual(response.context["knowledge_point_count"], len(stats))
        self.assertEqual(len(stats), 3)

    def test_knowledge_card_uses_same_normalisation_as_distribution(self):
        self._add_question("python循环", "卡片口径一致性")
        self._add_question("PYTHON函数", "大小写差异")

        self.client.force_login(self.teacher)
        response = self.client.get(self.url)

        stats = response.context["knowledge_stats"]
        self.assertEqual(response.context["knowledge_point_count"], len(stats))
        self.assertEqual(
            {item["knowledge_point"].replace(" ", "").lower() for item in stats},
            {"python循环", "python函数", "数据库索引"},
        )

    # ------------------------------------------------------------------
    # 回归：CSV 公式注入防护
    # ------------------------------------------------------------------

    def _export_csv(self, **params):
        """导出 CSV 并按行解析，断言针对实际导出内容而非辅助函数。"""
        params.setdefault("export", "csv")
        self.client.force_login(self.teacher)
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        return list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))

    def _csv_row(self, title_marker, rows=None):
        rows = rows if rows is not None else self._export_csv()
        header = rows[0]
        for row in rows[1:]:
            if title_marker in row[0]:
                return dict(zip(header, row))
        self.fail(f"未找到标题包含 {title_marker!r} 的导出行: {rows}")

    def test_csv_neutralises_formula_prefixes(self):
        payloads = [
            ("=SUM(1,2)", "等号"),
            ("+SUM(1,2)", "加号"),
            ("-SUM(1,2)", "减号"),
            ("@SUM(1,2)", "at 符号"),
            (" =SUM(1,2)", "前置空格"),
            ("\t=SUM(1,2)", "前置制表符"),
        ]
        for title, _label in payloads:
            Question.objects.create(
                group=self.group_a,
                author=self.student,
                title=title,
                knowledge_point="注入测试",
                content="公式注入回归。",
            )

        exported_titles = [row[0] for row in self._export_csv()[1:]]
        for title, label in payloads:
            self.assertIn(
                "'" + title,
                exported_titles,
                f"{label}开头的标题未被转义，实际导出: {exported_titles}",
            )
        # 未加前缀的原始写法不得出现在导出结果中
        self.assertNotIn("=SUM(1,2)", exported_titles)

    def test_csv_neutralises_all_user_text_columns(self):
        evil_user = User.objects.create_user(username="=1+1", password="StrongPass123")
        evil_group = StudyGroup.objects.create(
            title="+cmd|' /C calc'!A0", creator=self.student, max_num=10
        )
        Question.objects.create(
            group=evil_group,
            author=evil_user,
            title="=SUM(1,2)",
            knowledge_point="@SUM(1,2)",
            content="四列同时注入。",
        )

        row = self._csv_row("SUM(1,2)")
        for column in ("问题标题", "学习小组", "提问人", "知识点"):
            self.assertTrue(
                row[column].startswith("'"),
                f"{column} 未做转义: {row[column]!r}",
            )

    def test_csv_neutralises_knowledge_point_injection(self):
        Question.objects.create(
            group=self.group_a,
            author=self.student,
            title="知识点注入",
            knowledge_point="=cmd|' /C calc'!A0",
            content="知识点列注入。",
        )

        row = self._csv_row("知识点注入")
        self.assertEqual(row["知识点"], "'=cmd|' /C calc'!A0")

    def test_csv_keeps_normal_content_and_numeric_columns_intact(self):
        Question.objects.create(
            group=self.group_a,
            author=self.student,
            title="二分查找边界条件怎么确定",
            knowledge_point="Python基础",
            content="正常中文内容。",
        )

        rows = self._export_csv()
        row = self._csv_row("二分查找边界条件", rows)

        self.assertEqual(row["问题标题"], "二分查找边界条件怎么确定")
        self.assertEqual(row["知识点"], "Python基础")
        self.assertEqual(row["学习小组"], self.group_a.title)
        self.assertEqual(row["提问人"], self.student.get_username())
        self.assertEqual(row["回答数"], "0")
        self.assertRegex(row["创建时间"], r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")
        self.assertRegex(row["导出时间"], r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")

        # 正常中文不得被误加前缀
        for column in ("问题标题", "知识点", "学习小组", "提问人"):
            self.assertFalse(row[column].startswith("'"), f"{column} 被误改")

        # 有回答的问题，回答数必须仍是纯数字
        self.assertEqual(self._csv_row("Python循环问题", rows)["回答数"], "2")

    def test_csv_format_and_group_filter_preserved_after_sanitising(self):
        self.client.force_login(self.teacher)
        response = self.client.get(
            self.url, {"group": self.group_a.pk, "export": "csv"}
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(b"\xef\xbb\xbf"), "UTF-8 BOM 丢失")
        self.assertRegex(
            response["Content-Disposition"],
            r"teacher_dashboard_questions_\d{8}_\d{6}\.csv",
        )

        rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
        self.assertEqual(rows[0][-1], "导出时间")
        self.assertEqual(
            {row[0] for row in rows[1:]},
            {"Python循环问题", "Python函数问题"},
        )

    # ------------------------------------------------------------------
    # 第四轮：边界补齐（仅补缺失覆盖，不改业务语义）
    # ------------------------------------------------------------------

    def test_empty_group_param_keeps_full_scope(self):
        """空值与纯空白等同于不筛选，不得被误判为无效筛选。"""
        self.client.force_login(self.teacher)
        baseline = self.client.get(self.url).context["unresolved_count"]
        self.assertEqual(baseline, 3)

        for raw in ("", "   ", "\t"):
            response = self.client.get(self.url, {"group": raw})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.context["unresolved_count"], baseline)
            self.assertEqual(response.context["selected_group_id"], "")
            self.assertNotContains(response, "筛选参数无效")

    def test_negative_and_zero_group_param_are_invalid(self):
        """负数和零是合法整数但不存在对应小组，应走无效分支而非 500。"""
        self.client.force_login(self.teacher)
        for raw in ("-1", "0", "-999"):
            response = self.client.get(self.url, {"group": raw})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.context["unresolved_count"], 0)
            self.assertEqual(response.context["selected_group_id"], "")
            self.assertContains(response, "不存在")

    def test_group_param_with_surrounding_spaces_is_accepted(self):
        """前后空格应被 strip 掉，仍能正确筛选。"""
        self.client.force_login(self.teacher)
        response = self.client.get(self.url, {"group": f"  {self.group_a.pk}  "})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["unresolved_count"], 2)
        self.assertEqual(response.context["selected_group_id"], str(self.group_a.pk))

    def test_knowledge_point_tab_newline_and_fullwidth_are_merged(self):
        """制表符、换行、全角空格同样参与归一化，不能拆成多个知识点。"""
        self._add_question("Python\t基础", "制表符分隔")
        self._add_question("Python\n基础", "换行分隔")
        self._add_question("Python\u3000基础", "全角空格分隔")

        self.client.force_login(self.teacher)
        response = self.client.get(self.url)

        stats = response.context["knowledge_stats"]
        merged = [item for item in stats if item["question_count"] == 3]
        self.assertEqual(len(merged), 1, f"三种空白写法应合并为一组，实际: {stats}")
        self.assertEqual(
            re.sub(r"\s+", "", merged[0]["knowledge_point"]).lower(),
            "python基础",
        )
        self.assertEqual(response.context["knowledge_point_count"], len(stats))

    def test_csv_neutralises_newline_carriage_return_bom_and_fullwidth(self):
        """公式标记前的换行、回车、BOM、全角空格都必须被识别。"""
        payloads = [
            ("\n=SUM(1,2)", "换行"),
            ("\r=SUM(1,2)", "回车"),
            ("\ufeff=SUM(1,2)", "BOM"),
            ("\u3000=SUM(1,2)", "全角空格"),
        ]
        for title, _label in payloads:
            Question.objects.create(
                group=self.group_a,
                author=self.student,
                title=title,
                knowledge_point="注入测试",
                content="前缀边界回归。",
            )

        exported = [row[0] for row in self._export_csv()[1:]]
        for title, label in payloads:
            self.assertIn(
                "'" + title,
                exported,
                f"{label}前缀未被转义，实际导出: {exported}",
            )

    def test_knowledge_point_display_name_has_no_residual_whitespace(self):
        """展示名必须与归一化口径一致，不得残留制表符/换行/回车/全角空格。"""
        variants = [
            "\tPython基础",
            "\nPython基础",
            "\rPython基础",
            "\u3000Python基础",
            "python基础",
            "Python 基础",
        ]
        for index, variant in enumerate(variants):
            self._add_question(variant, f"展示名回归{index}")

        self.client.force_login(self.teacher)
        response = self.client.get(self.url)

        stats = response.context["knowledge_stats"]
        merged = [item for item in stats if item["question_count"] == len(variants)]
        self.assertEqual(len(merged), 1, f"六种写法应合并为一组，实际: {stats}")

        label = merged[0]["knowledge_point"]
        for blank in (" ", "\t", "\n", "\r", "\u3000"):
            self.assertNotIn(blank, label, f"展示名残留空白字符: {label!r}")
        self.assertEqual(label, "Python基础")

        # 分组数量与问题总数不得因展示名处理而变化
        self.assertEqual(response.context["knowledge_point_count"], len(stats))
        self.assertEqual(
            sum(item["question_count"] for item in stats),
            response.context["unresolved_count"],
        )


class CoreIndicatorTests(TestCase):
    """核心数据指标调整后的统计口径与展示测试。"""

    def setUp(self):
        self.teacher = User.objects.create_user(
            username="teacher", password="StrongPass123"
        )
        self.teacher.profile.role = UserProfile.Role.TEACHER
        self.teacher.profile.save()
        self.student = User.objects.create_user(
            username="student", password="StrongPass123"
        )
        self.group_a = StudyGroup.objects.create(title="A组", creator=self.student, max_num=10)
        self.group_b = StudyGroup.objects.create(title="B组", creator=self.student, max_num=10)
        self.url = reverse("dashboard:teacher")
        self.client.force_login(self.teacher)

    @staticmethod
    def _local_datetime(day, hour=12, minute=0, second=0):
        """按项目时区构造 aware datetime，模拟 user 在本地时间发布问题。"""
        return timezone.make_aware(
            datetime.combine(day, time(hour, minute, second)),
            timezone.get_current_timezone(),
        )

    def _add_question(
        self, group, title, status=Question.Status.PENDING, created_at=None
    ):
        question = Question.objects.create(
            group=group,
            author=self.student,
            title=title,
            knowledge_point="知识点",
            content="内容",
            status=status,
        )
        if created_at is not None:
            Question.objects.filter(pk=question.pk).update(created_at=created_at)
        return question

    def _metrics(self, params=None):
        response = self.client.get(self.url, params or {})
        self.assertEqual(response.status_code, 200)
        return response

    # --- 本周新增问题 ---

    def test_weekly_new_count_uses_monday_start_boundary(self):
        today = timezone.localdate()
        monday = today - timedelta(days=today.weekday())
        last_sunday = monday - timedelta(days=1)

        self._add_question(
            self.group_a, "周一问题", created_at=self._local_datetime(monday, 0, 0, 1)
        )
        self._add_question(
            self.group_a,
            "上周日问题",
            created_at=self._local_datetime(last_sunday, 23, 59, 59),
        )

        self.assertEqual(self._metrics().context["weekly_new_count"], 1)

    @patch("dashboard.views.timezone.localdate")
    def test_weekly_new_count_crosses_month_and_year_boundaries(self, mock_localdate):
        # 2026-01-01 为周四，所在自然周是 2025-12-29 ~ 2026-01-01
        new_year = date(2026, 1, 1)
        year_monday = new_year - timedelta(days=new_year.weekday())
        self.assertEqual(year_monday.year, 2025)
        mock_localdate.return_value = new_year
        self._add_question(
            self.group_a,
            "跨年前周日",
            created_at=self._local_datetime(year_monday - timedelta(days=1)),
        )
        self._add_question(
            self.group_a, "跨年周一", created_at=self._local_datetime(year_monday)
        )
        self._add_question(
            self.group_a, "元旦", created_at=self._local_datetime(new_year)
        )
        self.assertEqual(self._metrics().context["weekly_new_count"], 2)

        Question.objects.all().delete()

        # 2026-03-01 为周日，所在自然周是 2026-02-23 ~ 2026-03-01
        month_end = date(2026, 3, 1)
        month_monday = month_end - timedelta(days=month_end.weekday())
        self.assertEqual(month_monday.month, 2)
        mock_localdate.return_value = month_end
        self._add_question(
            self.group_a,
            "上月末周日",
            created_at=self._local_datetime(month_monday - timedelta(days=1)),
        )
        self._add_question(
            self.group_a, "本月初周一", created_at=self._local_datetime(month_monday)
        )
        self._add_question(
            self.group_a, "月末周日", created_at=self._local_datetime(month_end)
        )
        self.assertEqual(self._metrics().context["weekly_new_count"], 2)

    def test_weekly_new_count_includes_pending_and_resolved(self):
        created_at = self._local_datetime(timezone.localdate())
        self._add_question(self.group_a, "本周待解决", created_at=created_at)
        self._add_question(
            self.group_a,
            "本周已解决",
            status=Question.Status.RESOLVED,
            created_at=created_at,
        )
        self.assertEqual(self._metrics().context["weekly_new_count"], 2)

    # --- 小组筛选与回答计数 ---

    def test_group_filter_applies_to_all_four_metrics(self):
        created_at = self._local_datetime(timezone.localdate())

        qa = self._add_question(self.group_a, "A待解决", created_at=created_at)
        self._add_question(
            self.group_a,
            "A已解决",
            status=Question.Status.RESOLVED,
            created_at=created_at,
        )
        Answer.objects.create(question=qa, author=self.student, content="回答1")
        Answer.objects.create(question=qa, author=self.teacher, content="回答2")

        qb = self._add_question(self.group_b, "B待解决1", created_at=created_at)
        self._add_question(self.group_b, "B待解决2", created_at=created_at)
        Answer.objects.create(question=qb, author=self.student, content="回答3")

        a = self._metrics({"group": self.group_a.pk}).context
        self.assertEqual(a["unresolved_count"], 1)
        self.assertEqual(a["weekly_new_count"], 2)
        self.assertEqual(a["total_answer_count"], 2)
        self.assertEqual(a["resolution_rate"], 50.0)

        b = self._metrics({"group": self.group_b.pk}).context
        self.assertEqual(b["unresolved_count"], 2)
        self.assertEqual(b["weekly_new_count"], 2)
        self.assertEqual(b["total_answer_count"], 1)
        self.assertEqual(b["resolution_rate"], 0.0)

    def test_total_answer_count_counts_rows_and_ignores_answer_likes(self):
        q1 = self._add_question(self.group_a, "问题1")
        q2 = self._add_question(self.group_a, "问题2")
        a1 = Answer.objects.create(question=q1, author=self.student, content="回答1")
        Answer.objects.create(question=q1, author=self.teacher, content="回答2")
        Answer.objects.create(question=q2, author=self.student, content="回答3")

        AnswerLike.objects.create(answer=a1, user=self.student)
        AnswerLike.objects.create(answer=a1, user=self.teacher)

        self.assertEqual(self._metrics().context["total_answer_count"], 3)

    # --- 解决率 ---

    def test_resolution_rate_is_zero_when_no_questions(self):
        response = self._metrics()
        self.assertEqual(response.context["total_question_count"], 0)
        self.assertEqual(response.context["resolution_rate"], 0.0)
        self.assertContains(response, "0.0%")

    def test_resolution_rate_extremes_mixed_and_rounding(self):
        self._add_question(self.group_a, "待解决")
        self.assertEqual(self._metrics().context["resolution_rate"], 0.0)

        Question.objects.all().delete()
        self._add_question(
            self.group_a, "已解决", status=Question.Status.RESOLVED
        )
        self.assertEqual(self._metrics().context["resolution_rate"], 100.0)

        Question.objects.all().delete()
        self._add_question(
            self.group_a, "已解决", status=Question.Status.RESOLVED
        )
        self._add_question(self.group_a, "待解决1")
        self._add_question(self.group_a, "待解决2")
        self.assertEqual(self._metrics().context["resolution_rate"], 33.3)

    def test_abnormal_status_counts_in_denominator_but_not_numerator(self):
        self._add_question(
            self.group_a, "已解决", status=Question.Status.RESOLVED
        )
        self._add_question(self.group_a, "异常状态", status="archived")

        response = self._metrics()
        self.assertEqual(response.context["total_question_count"], 2)
        self.assertEqual(response.context["resolution_rate"], 50.0)

    # --- 模板展示与兼容性 ---

    def test_core_cards_render_titles_values_and_percent(self):
        created_at = self._local_datetime(timezone.localdate())
        q = self._add_question(self.group_a, "本周问题", created_at=created_at)
        self._add_question(
            self.group_a,
            "已解决问题",
            status=Question.Status.RESOLVED,
            created_at=created_at,
        )
        Answer.objects.create(question=q, author=self.student, content="回答")

        response = self._metrics()
        html = response.content.decode()

        self.assertEqual(html.count('class="dashboard-stat-card"'), 4)
        for title in ("待解决问题", "本周新增问题", "累计回答数量", "问题解决率"):
            self.assertContains(
                response, f'<span class="stat-card-label">{title}</span>'
            )
        self.assertContains(response, "50.0%")
        # 第一张卡片原有行为不变
        self.assertContains(response, "需要教师关注的问题")
        # 旧卡片标签已移除
        for old_label in ("涉及知识点", "待解决问题回答总数"):
            self.assertNotContains(
                response, f'<span class="stat-card-label">{old_label}</span>'
            )
        # 旧 context 键保留
        for key in ("resolved_count", "knowledge_point_count", "unresolved_answer_count"):
            self.assertIn(key, response.context)


class ActivityRankingTests(TestCase):
    """V1.3 阶段 2：两种活跃度排名的统计口径与边界。"""

    def setUp(self):
        self.teacher = User.objects.create_user(
            username="teacher", password="StrongPass123"
        )
        self.teacher.profile.role = UserProfile.Role.TEACHER
        self.teacher.profile.save(update_fields=["role"])

        # 超管默认由信号创建 profile.role=student，必须靠 is_superuser 排除。
        self.admin = User.objects.create_superuser(
            username="admin", email="admin@example.com", password="StrongPass123"
        )
        self.student_a = User.objects.create_user(
            username="student_a", password="StrongPass123"
        )
        self.student_b = User.objects.create_user(
            username="student_b", password="StrongPass123"
        )
        self.staff_student = User.objects.create_user(
            username="staff_student", password="StrongPass123"
        )
        self.staff_student.is_staff = True
        self.staff_student.save(update_fields=["is_staff"])
        self.student_zero = User.objects.create_user(
            username="student_zero", password="StrongPass123"
        )

        self.group_a = StudyGroup.objects.create(title="A组", creator=self.teacher, max_num=10)
        self.group_b = StudyGroup.objects.create(title="B组", creator=self.teacher, max_num=10)
        self.group_empty = StudyGroup.objects.create(title="空组", creator=self.teacher, max_num=10)

        GroupMember.objects.create(group=self.group_a, user=self.student_a)
        # owner 只是组内角色，该用户仍是学生，必须进入学生排名。
        GroupMember.objects.create(
            group=self.group_a, user=self.student_b, role="leader"
        )
        GroupMember.objects.create(group=self.group_a, user=self.admin)
        GroupMember.objects.create(group=self.group_a, user=self.staff_student)
        GroupMember.objects.create(group=self.group_a, user=self.student_zero)

        self.url = reverse("dashboard:teacher")
        self.client.force_login(self.teacher)

    def _question(
        self, group, author, title, status=Question.Status.PENDING, created_at=None
    ):
        question = Question.objects.create(
            group=group,
            author=author,
            title=title,
            knowledge_point="知识点",
            content="内容",
            status=status,
        )
        if created_at is not None:
            Question.objects.filter(pk=question.pk).update(created_at=created_at)
        return question

    def _answer(self, question, author, like_count=0):
        return Answer.objects.create(
            question=question, author=author, content="回答", like_count=like_count
        )

    def _response(self, params=None):
        response = self.client.get(self.url, params or {})
        self.assertEqual(response.status_code, 200)
        return response

    def test_group_activity_counts_questions_and_answers_without_duplication(self):
        """全部小组模式：教师/管理员产生的正常数据也计入，点赞记录不影响计数。"""
        qa1 = self._question(self.group_a, self.student_a, "A1")
        qa2 = self._question(self.group_a, self.teacher, "A2-教师提问")
        self._answer(qa1, self.student_b, like_count=3)
        self._answer(qa2, self.admin, like_count=5)
        AnswerLike.objects.create(answer=qa1.answers.first(), user=self.student_a)

        qb = self._question(self.group_b, self.student_a, "B1")
        self._answer(qb, self.student_a)

        response = self._response()
        rank = response.context["activity_rank"]
        self.assertEqual(response.context["activity_mode"], "group")
        self.assertTrue(all(item["type"] == "group" for item in rank))

        by_id = {item["id"]: item for item in rank}
        self.assertEqual(by_id[self.group_a.pk]["question_count"], 2)
        self.assertEqual(by_id[self.group_a.pk]["answer_count"], 2)
        self.assertEqual(by_id[self.group_a.pk]["total_count"], 4)
        self.assertEqual(by_id[self.group_b.pk]["question_count"], 1)
        self.assertEqual(by_id[self.group_b.pk]["answer_count"], 1)
        self.assertNotIn(self.group_empty.pk, by_id)

    def test_group_activity_ordering_tie_breaks_by_answer_question_id(self):
        """排序：总活动量 → 回答数 → 提问数 → 小组 ID 升序。"""
        self._question(self.group_b, self.student_a, "B1")
        self._question(self.group_b, self.student_a, "B2")

        qa = self._question(self.group_a, self.student_a, "A1")
        self._answer(qa, self.student_b)

        group_c = StudyGroup.objects.create(title="C组", creator=self.teacher, max_num=10)
        group_d = StudyGroup.objects.create(title="D组", creator=self.teacher, max_num=10)
        for group, title in ((group_c, "C1"), (group_d, "D1")):
            question = self._question(group, self.student_a, title)
            self._answer(question, self.student_b)

        rank = self._response().context["activity_rank"]
        self.assertEqual(
            [item["id"] for item in rank],
            [self.group_a.pk, group_c.pk, group_d.pk, self.group_b.pk],
        )

    def test_student_activity_excludes_teacher_admin_and_keeps_owner_student(self):
        """指定小组模式：排除教师与超管，保留 is_staff 学生和 owner 学生。"""
        qa1 = self._question(self.group_a, self.student_a, "A-student-a-1")
        qa2 = self._question(self.group_a, self.student_a, "A-student-a-2")
        self._answer(qa1, self.student_b, like_count=2)
        self._answer(qa2, self.student_b, like_count=1)

        self._question(self.group_a, self.admin, "A-admin")
        self._question(self.group_a, self.teacher, "A-teacher")
        self._question(self.group_a, self.staff_student, "A-staff")
        self._question(self.group_b, self.student_a, "B题不计入A组")

        response = self._response({"group": self.group_a.pk})
        rank = response.context["activity_rank"]
        self.assertEqual(response.context["activity_mode"], "student")
        self.assertTrue(all(item["type"] == "student" for item in rank))

        by_id = {item["id"]: item for item in rank}
        self.assertEqual(
            set(by_id),
            {self.student_a.pk, self.student_b.pk, self.staff_student.pk},
        )
        self.assertEqual(by_id[self.student_a.pk]["question_count"], 2)
        self.assertEqual(by_id[self.student_a.pk]["answer_count"], 0)
        self.assertEqual(by_id[self.student_b.pk]["question_count"], 0)
        self.assertEqual(by_id[self.student_b.pk]["answer_count"], 2)
        self.assertEqual(by_id[self.staff_student.pk]["question_count"], 1)
        self.assertEqual(
            [item["id"] for item in rank],
            [self.student_b.pk, self.student_a.pk, self.staff_student.pk],
        )

    def test_student_activity_hides_zero_activity_and_breaks_ties_by_user_id(self):
        """零活动学生不展示；并列时按用户 ID 升序。"""
        self._question(self.group_a, self.student_b, "先建但用户ID较大")
        self._question(self.group_a, self.student_a, "后建但用户ID较小")

        rank = self._response({"group": self.group_a.pk}).context["activity_rank"]
        self.assertEqual(
            [item["id"] for item in rank],
            [self.student_a.pk, self.student_b.pk],
        )
        self.assertNotIn(self.student_zero.pk, [item["id"] for item in rank])

    def test_student_answer_attributed_to_question_group(self):
        """回答数按 Answer.question.group 归属，而非回答者所属小组。"""
        GroupMember.objects.create(group=self.group_b, user=self.student_a)
        qa = self._question(self.group_a, self.student_b, "A题")
        qb = self._question(self.group_b, self.student_b, "B题")
        self._answer(qa, self.student_a)
        self._answer(qb, self.student_a)

        rank_a = self._response({"group": self.group_a.pk}).context["activity_rank"]
        rank_b = self._response({"group": self.group_b.pk}).context["activity_rank"]
        by_a = {item["id"]: item for item in rank_a}
        by_b = {item["id"]: item for item in rank_b}
        self.assertEqual(by_a[self.student_a.pk]["answer_count"], 1)
        self.assertEqual(by_b[self.student_a.pk]["answer_count"], 1)
        self.assertEqual(by_a[self.student_a.pk]["question_count"], 0)

    def test_invalid_group_filter_returns_empty_activity_rank(self):
        response = self._response({"group": "abc"})
        self.assertEqual(response.context["activity_mode"], "group")
        self.assertEqual(response.context["activity_rank"], [])

    def test_rank_context_keys_and_item_shape(self):
        question = self._question(self.group_a, self.student_a, "A1")
        self._answer(question, self.student_b)

        response = self._response()
        self.assertIn("activity_mode", response.context)
        self.assertIn("activity_rank", response.context)
        self.assertIn("hot_questions", response.context)
        item = response.context["activity_rank"][0]
        self.assertEqual(
            set(item),
            {
                "type", "id", "name",
                "question_count", "answer_count", "total_count",
            },
        )

    def test_original_context_keys_still_present(self):
        response = self._response()
        for key in (
            "unresolved_count", "weekly_new_count", "total_answer_count",
            "resolution_rate", "total_question_count", "resolved_count",
            "knowledge_point_count", "unresolved_answer_count", "top_five",
            "knowledge_stats", "overdue_count", "overdue_questions",
        ):
            self.assertIn(key, response.context)


class HotQuestionsTests(TestCase):
    """V1.3 阶段 2：问题互动热度 Top 10 的聚合与排序。"""

    def setUp(self):
        self.teacher = User.objects.create_user(
            username="teacher", password="StrongPass123"
        )
        self.teacher.profile.role = UserProfile.Role.TEACHER
        self.teacher.profile.save(update_fields=["role"])
        self.student = User.objects.create_user(
            username="student", password="StrongPass123"
        )
        self.group_a = StudyGroup.objects.create(title="A组", creator=self.teacher, max_num=10)
        self.group_b = StudyGroup.objects.create(title="B组", creator=self.teacher, max_num=10)
        self.url = reverse("dashboard:teacher")
        self.client.force_login(self.teacher)

    @staticmethod
    def _local_datetime(day, hour=12, minute=0):
        return timezone.make_aware(
            datetime.combine(day, time(hour, minute)),
            timezone.get_current_timezone(),
        )

    def _question(
        self, title, group=None, status=Question.Status.PENDING, created_at=None
    ):
        question = Question.objects.create(
            group=group or self.group_a,
            author=self.student,
            title=title,
            knowledge_point="知识点",
            content="内容",
            status=status,
        )
        if created_at is not None:
            Question.objects.filter(pk=question.pk).update(created_at=created_at)
        return question

    def _answer(self, question, like_count=0):
        return Answer.objects.create(
            question=question,
            author=self.student,
            content="回答",
            like_count=like_count,
        )

    def _hot(self, params=None):
        response = self.client.get(self.url, params or {})
        self.assertEqual(response.status_code, 200)
        return list(response.context["hot_questions"])

    def test_hot_questions_include_resolved_and_sort_by_likes_count_created_id(self):
        today = timezone.localdate()
        noon = self._local_datetime(today, 12)

        q1 = self._question("多回答", created_at=noon)
        self._answer(q1, 3)
        self._answer(q1, 1)  # 4 赞 / 2 回答

        q2 = self._question(
            "已解决高赞", status=Question.Status.RESOLVED,
            created_at=noon + timedelta(hours=1),
        )
        self._answer(q2, 4)  # 4 赞 / 1 回答 / 较新

        q3 = self._question("较早高赞", created_at=noon - timedelta(hours=1))
        self._answer(q3, 4)  # 4 赞 / 1 回答 / 较早

        q5 = self._question("零赞回答", created_at=noon)
        self._answer(q5, 0)

        q4 = self._question("无回答", created_at=noon)

        hot = self._hot()
        self.assertEqual(
            [question.pk for question in hot],
            [q1.pk, q2.pk, q3.pk, q5.pk, q4.pk],
        )
        self.assertIn(q2.pk, [question.pk for question in hot])
        self.assertEqual(hot[-1].answer_count, 0)
        self.assertEqual(hot[-1].answer_like_count, 0)
        self.assertIsNotNone(hot[-1].answer_like_count)

    def test_hot_questions_like_count_ignores_answerlike_rows(self):
        question = self._question("点赞重复测试")
        answer = self._answer(question, 5)
        AnswerLike.objects.create(answer=answer, user=self.student)
        AnswerLike.objects.create(answer=answer, user=self.teacher)

        hot = self._hot()
        self.assertEqual(hot[0].answer_like_count, 5)
        self.assertEqual(hot[0].answer_count, 1)

    def test_hot_questions_top10_and_group_filter(self):
        for index in range(12):
            question = self._question(f"A题{index}")
            self._answer(question, like_count=index)
        qb = self._question("B题高赞", group=self.group_b)
        self._answer(qb, like_count=999)

        all_hot = self._hot()
        self.assertEqual(len(all_hot), 10)
        self.assertEqual(all_hot[0].pk, qb.pk)
        self.assertEqual(
            [question.answer_like_count for question in all_hot[:3]],
            [999, 11, 10],
        )

        scoped = self._hot({"group": self.group_a.pk})
        self.assertTrue(all(question.group_id == self.group_a.pk for question in scoped))
        self.assertNotIn(qb.pk, [question.pk for question in scoped])

    def test_hot_questions_empty_when_no_questions(self):
        self.assertEqual(self._hot(), [])
