"""问题发布与检索模块（PR #2 / REQ-03）整合后的验收测试。

本文件独立于 questions/tests.py，不修改原有回归测试。
所有用例基于当前 main 的模型：StudyGroup.title / StudyGroup.creator、
GroupMember(role="leader"|"member")、UserProfile 无 display_name。
"""

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from answers.models import Answer, AnswerLike
from study_groups.models import GroupMember, StudyGroup

from .models import Question


def make_teacher(user):
    """把用户标记为教师身份。"""
    profile = user.profile
    profile.role = "teacher"
    profile.save(update_fields=["role"])
    return user


class QuestionModuleIntegrationTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher(
            User.objects.create_user(username="teacher1", password="StrongPass123")
        )
        self.alice = User.objects.create_user(username="alice", password="StrongPass123")
        self.bob = User.objects.create_user(username="bob", password="StrongPass123")
        self.outsider = User.objects.create_user(
            username="outsider", password="StrongPass123"
        )

        self.group_a = StudyGroup.objects.create(
            title="Python 组", creator=self.teacher, max_num=10
        )
        self.group_b = StudyGroup.objects.create(
            title="Java 组", creator=self.teacher, max_num=10
        )

        GroupMember.objects.create(
            group=self.group_a, user=self.alice, role="leader"
        )
        GroupMember.objects.create(
            group=self.group_a, user=self.bob, role="member"
        )
        GroupMember.objects.create(
            group=self.group_b, user=self.bob, role="leader"
        )

        self.q_a = Question.objects.create(
            group=self.group_a,
            author=self.alice,
            title="二分查找边界条件",
            knowledge_point="二分查找",
            content="左闭右开区间应该怎么写？",
        )
        self.q_b = Question.objects.create(
            group=self.group_b,
            author=self.bob,
            title="Java 集合框架",
            knowledge_point="集合",
            content="HashMap 扩容机制是怎样的？",
        )

    # ---------- 可见性 ----------

    def test_teacher_sees_all_questions(self):
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("questions:list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.q_a.title)
        self.assertContains(response, self.q_b.title)
        self.assertEqual(response.context["result_count"], 2)

    def test_student_sees_only_joined_group_questions(self):
        self.client.force_login(self.alice)
        response = self.client.get(reverse("questions:list"))
        self.assertContains(response, self.q_a.title)
        self.assertNotContains(response, self.q_b.title)
        self.assertEqual(response.context["result_count"], 1)

    def test_outsider_sees_nothing_and_cannot_open_detail(self):
        self.client.force_login(self.outsider)
        response = self.client.get(reverse("questions:list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["result_count"], 0)
        self.assertNotContains(response, self.q_a.title)

        detail = self.client.get(reverse("questions:detail", args=[self.q_a.pk]))
        self.assertEqual(detail.status_code, 403)

    # ---------- 检索 ----------

    def test_keyword_search_matches_title_content_and_knowledge_point(self):
        self.client.force_login(self.teacher)

        by_title = self.client.get(reverse("questions:list"), {"keyword": "二分"})
        self.assertEqual(list(by_title.context["questions"]), [self.q_a])

        by_content = self.client.get(reverse("questions:list"), {"keyword": "HashMap"})
        self.assertEqual(list(by_content.context["questions"]), [self.q_b])

        by_point = self.client.get(reverse("questions:list"), {"keyword": "集合"})
        self.assertEqual(list(by_point.context["questions"]), [self.q_b])

    def test_group_filter(self):
        self.client.force_login(self.teacher)
        response = self.client.get(
            reverse("questions:list"), {"group": str(self.group_b.pk)}
        )
        self.assertEqual(list(response.context["questions"]), [self.q_b])

    def test_group_id_alias_is_supported(self):
        self.client.force_login(self.teacher)
        response = self.client.get(
            reverse("questions:list"), {"group_id": str(self.group_a.pk)}
        )
        self.assertEqual(list(response.context["questions"]), [self.q_a])

    def test_keyword_alias_q_is_supported(self):
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("questions:list"), {"q": "二分"})
        self.assertEqual(list(response.context["questions"]), [self.q_a])

    def test_knowledge_point_filter(self):
        self.client.force_login(self.teacher)
        response = self.client.get(
            reverse("questions:list"), {"knowledge_point": "二分查找"}
        )
        self.assertEqual(list(response.context["questions"]), [self.q_a])

    def test_status_filter(self):
        self.q_a.status = Question.Status.RESOLVED
        self.q_a.save(update_fields=["status"])
        self.client.force_login(self.teacher)

        pending = self.client.get(
            reverse("questions:list"), {"status": Question.Status.PENDING}
        )
        self.assertEqual(list(pending.context["questions"]), [self.q_b])

        resolved = self.client.get(
            reverse("questions:list"), {"status": Question.Status.RESOLVED}
        )
        self.assertEqual(list(resolved.context["questions"]), [self.q_a])

    def test_combined_filters(self):
        self.client.force_login(self.teacher)
        response = self.client.get(
            reverse("questions:list"),
            {
                "keyword": "二分",
                "group": str(self.group_a.pk),
                "knowledge_point": "二分查找",
                "status": Question.Status.PENDING,
            },
        )
        self.assertEqual(list(response.context["questions"]), [self.q_a])

        empty = self.client.get(
            reverse("questions:list"),
            {
                "keyword": "二分",
                "group": str(self.group_b.pk),
            },
        )
        self.assertEqual(list(empty.context["questions"]), [])

    # ---------- 分页 ----------

    def test_pagination_shows_ten_per_page(self):
        for i in range(12):
            Question.objects.create(
                group=self.group_a,
                author=self.alice,
                title=f"补充问题 {i}",
                content="这是一个足够长的问题详情。",
            )

        self.client.force_login(self.alice)
        first = self.client.get(reverse("questions:list"))
        self.assertEqual(len(first.context["questions"]), 10)
        self.assertTrue(first.context["page_obj"].has_next())
        self.assertEqual(first.context["result_count"], 13)

        second = self.client.get(reverse("questions:list"), {"page": 2})
        self.assertEqual(len(second.context["questions"]), 3)
        self.assertFalse(second.context["page_obj"].has_next())

    def test_invalid_page_falls_back_to_first_page(self):
        for i in range(12):
            Question.objects.create(
                group=self.group_a,
                author=self.alice,
                title=f"补充问题 {i}",
                content="这是一个足够长的问题详情。",
            )
        self.client.force_login(self.alice)
        response = self.client.get(reverse("questions:list"), {"page": "abc"})
        self.assertEqual(response.context["page_obj"].number, 1)

    def test_pagination_keeps_query_string(self):
        for i in range(12):
            Question.objects.create(
                group=self.group_a,
                author=self.alice,
                title=f"测试问题 {i}",
                content="这是一个足够长的问题详情。",
            )
        self.client.force_login(self.alice)
        response = self.client.get(reverse("questions:list"), {"keyword": "测试"})
        query_string = response.context["query_string"]
        self.assertIn("keyword=", query_string)
        self.assertNotIn("page=", query_string)
        self.assertContains(response, "page=2")

    def test_empty_result_shows_hint(self):
        self.client.force_login(self.teacher)
        response = self.client.get(
            reverse("questions:list"), {"keyword": "不存在的关键字xyz"}
        )
        self.assertContains(response, "暂时没有找到相关问题")

    # ---------- 发布 ----------

    def test_student_form_lists_only_joined_groups(self):
        self.client.force_login(self.alice)
        response = self.client.get(reverse("questions:create"))
        groups = list(response.context["form"].fields["group"].queryset)
        self.assertEqual(groups, [self.group_a])

    def test_teacher_form_lists_all_groups(self):
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("questions:create"))
        groups = set(response.context["form"].fields["group"].queryset)
        self.assertEqual(groups, {self.group_a, self.group_b})

    def test_student_without_group_sees_hint(self):
        self.client.force_login(self.outsider)
        response = self.client.get(reverse("questions:create"))
        self.assertFalse(response.context["has_groups"])
        self.assertContains(response, "你还没有加入任何小组")

    def test_member_can_publish_in_joined_group(self):
        self.client.force_login(self.alice)
        response = self.client.post(
            reverse("questions:create"),
            {
                "group": self.group_a.pk,
                "title": "新的问题标题",
                "knowledge_point": "基础",
                "content": "这是一个新的问题详情。",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            Question.objects.filter(author=self.alice, title="新的问题标题").exists()
        )

    def test_non_member_post_cannot_publish_to_other_group(self):
        before = Question.objects.count()
        self.client.force_login(self.alice)
        response = self.client.post(
            reverse("questions:create"),
            {
                "group": self.group_b.pk,
                "title": "越权发布的问题",
                "knowledge_point": "越权",
                "content": "这段内容不应被写入数据库。",
            },
        )
        # 小组下拉已限定可选范围，越权提交被表单拦下，不会创建数据。
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Question.objects.count(), before)
        self.assertContains(response, "请选择你已加入的学习小组")

    def test_teacher_can_publish_in_any_group(self):
        self.client.force_login(self.teacher)
        response = self.client.post(
            reverse("questions:create"),
            {
                "group": self.group_b.pk,
                "title": "教师发布的问题",
                "knowledge_point": "教学",
                "content": "教师可以向任意小组发布问题。",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            Question.objects.filter(
                author=self.teacher, group=self.group_b
            ).exists()
        )

    def test_create_prefills_group_from_query_string(self):
        self.client.force_login(self.alice)
        response = self.client.get(
            reverse("questions:create"), {"group": str(self.group_a.pk)}
        )
        self.assertEqual(
            response.context["form"].initial["group"], self.group_a.pk
        )

    def test_create_ignores_unjoined_group_in_query_string(self):
        self.client.force_login(self.alice)
        response = self.client.get(
            reverse("questions:create"), {"group": str(self.group_b.pk)}
        )
        self.assertNotIn("group", response.context["form"].initial)

    # ---------- 编辑 / 删除 ----------

    def test_only_author_can_edit(self):
        self.client.force_login(self.bob)
        response = self.client.get(reverse("questions:edit", args=[self.q_a.pk]))
        self.assertEqual(response.status_code, 403)

        self.client.force_login(self.alice)
        response = self.client.post(
            reverse("questions:edit", args=[self.q_a.pk]),
            {
                "group": self.group_a.pk,
                "title": "二分查找边界条件（修订）",
                "knowledge_point": "二分查找",
                "content": "补充说明左右边界的取法。",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.q_a.refresh_from_db()
        self.assertEqual(self.q_a.title, "二分查找边界条件（修订）")

    def test_edit_cannot_move_question_to_unjoined_group(self):
        self.client.force_login(self.alice)
        response = self.client.post(
            reverse("questions:edit", args=[self.q_a.pk]),
            {
                "group": self.group_b.pk,
                "title": "二分查找边界条件",
                "knowledge_point": "二分查找",
                "content": "左闭右开区间应该怎么写？",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.q_a.refresh_from_db()
        self.assertEqual(self.q_a.group_id, self.group_a.pk)

    def test_only_author_can_delete(self):
        self.client.force_login(self.bob)
        response = self.client.get(reverse("questions:delete", args=[self.q_a.pk]))
        self.assertEqual(response.status_code, 403)

        self.client.force_login(self.alice)
        response = self.client.post(reverse("questions:delete", args=[self.q_a.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Question.objects.filter(pk=self.q_a.pk).exists())

    # ---------- 详情 / 点赞状态 ----------

    def test_detail_shows_answers_and_like_state(self):
        answer = Answer.objects.create(
            question=self.q_a,
            author=self.bob,
            content="因为两种写法对应的搜索区间不同。",
        )
        AnswerLike.objects.create(answer=answer, user=self.alice)

        self.client.force_login(self.alice)
        response = self.client.get(reverse("questions:detail", args=[self.q_a.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["answer_count"], 1)
        self.assertIn(answer.pk, response.context["liked_answer_ids"])
        self.assertContains(response, "fa-solid fa-heart")

    def test_detail_marks_unliked_answer(self):
        answer = Answer.objects.create(
            question=self.q_a,
            author=self.bob,
            content="这是没有点赞的回答。",
        )
        self.client.force_login(self.alice)
        response = self.client.get(reverse("questions:detail", args=[self.q_a.pk]))
        self.assertNotIn(answer.pk, response.context["liked_answer_ids"])
        self.assertContains(response, "fa-regular fa-heart")

    # ---------- 采纳 ----------

    def test_only_author_can_accept(self):
        answer = Answer.objects.create(
            question=self.q_a,
            author=self.bob,
            content="建议使用闭区间写法。",
        )
        self.client.force_login(self.bob)
        response = self.client.post(
            reverse("questions:accept_answer", args=[self.q_a.pk, answer.pk])
        )
        self.assertEqual(response.status_code, 403)
        self.q_a.refresh_from_db()
        self.assertEqual(self.q_a.status, Question.Status.PENDING)

    def test_cannot_accept_answer_from_another_question(self):
        foreign_answer = Answer.objects.create(
            question=self.q_b,
            author=self.bob,
            content="这是另一个问题的回答。",
        )
        self.client.force_login(self.alice)
        response = self.client.post(
            reverse(
                "questions:accept_answer", args=[self.q_a.pk, foreign_answer.pk]
            )
        )
        self.assertEqual(response.status_code, 404)
        foreign_answer.refresh_from_db()
        self.assertFalse(foreign_answer.is_accepted)

    def test_accept_sets_status_and_clears_previous_mark(self):
        first = Answer.objects.create(
            question=self.q_a, author=self.bob, content="第一个回答内容。"
        )
        second = Answer.objects.create(
            question=self.q_a, author=self.bob, content="第二个回答内容。"
        )
        self.client.force_login(self.alice)
        response = self.client.post(
            reverse("questions:accept_answer", args=[self.q_a.pk, first.pk])
        )
        self.assertEqual(response.status_code, 302)

        self.q_a.refresh_from_db()
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(self.q_a.status, Question.Status.RESOLVED)
        self.assertTrue(first.is_accepted)
        self.assertFalse(second.is_accepted)
        self.assertIsNotNone(first.accepted_at)

    def test_resolved_question_cannot_be_reaccepted(self):
        answer = Answer.objects.create(
            question=self.q_a, author=self.bob, content="采用闭区间写法。"
        )
        self.client.force_login(self.alice)
        self.client.post(
            reverse("questions:accept_answer", args=[self.q_a.pk, answer.pk])
        )
        second = self.client.post(
            reverse("questions:accept_answer", args=[self.q_a.pk, answer.pk])
        )
        self.assertEqual(second.status_code, 302)
        self.q_a.refresh_from_db()
        self.assertEqual(self.q_a.status, Question.Status.RESOLVED)
        self.assertEqual(self.q_a.answers.filter(is_accepted=True).count(), 1)
