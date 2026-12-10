"""辛梦珂模块增强功能的补充测试（不影响 questions/tests.py）。"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from study_groups.models import GroupMember, StudyGroup

from .models import Question

User = get_user_model()


class QuestionSearchTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="xmoke", password="test-pass-123"
        )
        self.other = User.objects.create_user(
            username="other", password="test-pass-123"
        )

        self.group_a = StudyGroup.objects.create(
            name="Python 组", owner=self.user
        )
        self.group_b = StudyGroup.objects.create(
            name="Java 组", owner=self.other
        )
        GroupMember.objects.create(
            group=self.group_a, user=self.user,
            role=GroupMember.Role.OWNER,
        )
        GroupMember.objects.create(
            group=self.group_b, user=self.other,
            role=GroupMember.Role.OWNER,
        )

        self.q1 = Question.objects.create(
            group=self.group_a, author=self.user,
            title="二分查找边界条件", knowledge_point="二分查找",
            content="左闭右开区间怎么写",
        )
        self.q2 = Question.objects.create(
            group=self.group_b, author=self.other,
            title="Java 集合框架", knowledge_point="集合",
            content="HashMap 扩容机制",
        )
        self.client.login(username="xmoke", password="test-pass-123")

    def test_only_visible_groups_are_listed(self):
        response = self.client.get(reverse("questions:list"))
        self.assertEqual(response.status_code, 200)
        choices = response.context["form"].fields["group"].choices
        self.assertIn((str(self.group_a.pk), self.group_a.name), choices)
        self.assertNotIn((str(self.group_b.pk), self.group_b.name), choices)

    def test_student_cannot_see_other_groups_questions(self):
        response = self.client.get(reverse("questions:list"))
        self.assertContains(response, self.q1.title)
        self.assertNotContains(response, self.q2.title)

    def test_group_filter(self):
        response = self.client.get(
            reverse("questions:list"), {"group": str(self.group_a.pk)}
        )
        self.assertEqual(list(response.context["questions"]), [self.q1])

    def test_group_id_alias(self):
        response = self.client.get(
            reverse("questions:list"), {"group_id": str(self.group_a.pk)}
        )
        self.assertEqual(list(response.context["questions"]), [self.q1])

    def test_keyword_alias_q(self):
        response = self.client.get(
            reverse("questions:list"), {"q": "二分"}
        )
        self.assertEqual(list(response.context["questions"]), [self.q1])

    def test_keyword_matches_knowledge_point(self):
        response = self.client.get(
            reverse("questions:list"), {"keyword": "二分查找"}
        )
        self.assertEqual(list(response.context["questions"]), [self.q1])

    def test_pagination(self):
        for i in range(12):
            Question.objects.create(
                group=self.group_a, author=self.user,
                title=f"测试问题 {i}", content="这是一个足够长的问题详情",
            )
        response = self.client.get(reverse("questions:list"))
        self.assertEqual(len(response.context["questions"]), 10)
        self.assertTrue(response.context["page_obj"].has_next())
        self.assertEqual(response.context["result_count"], 13)

        page2 = self.client.get(reverse("questions:list"), {"page": 2})
        self.assertEqual(len(page2.context["questions"]), 3)

    def test_invalid_page_falls_back_to_last_page(self):
        for i in range(12):
            Question.objects.create(
                group=self.group_a, author=self.user,
                title=f"测试问题 {i}", content="这是一个足够长的问题详情",
            )
        response = self.client.get(reverse("questions:list"), {"page": "abc"})
        self.assertEqual(response.context["page_obj"].number, 1)

    def test_pagination_keeps_query_string(self):
        for i in range(12):
            Question.objects.create(
                group=self.group_a, author=self.user,
                title=f"测试问题 {i}", content="这是一个足够长的问题详情",
            )
        response = self.client.get(
            reverse("questions:list"), {"keyword": "测试"}
        )
        self.assertIn("keyword=%E6%B5%8B%E8%AF%95", response.context["query_string"])

    def test_create_prefills_group_from_get(self):
        response = self.client.get(
            reverse("questions:create"), {"group": str(self.group_a.pk)}
        )
        self.assertEqual(response.context["form"].initial["group"], self.group_a.pk)

    def test_create_ignores_group_not_joined(self):
        response = self.client.get(
            reverse("questions:create"), {"group": str(self.group_b.pk)}
        )
        self.assertNotIn("group", response.context["form"].initial)

    def test_empty_post_shows_validation_errors(self):
        response = self.client.post(reverse("questions:create"), {})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.assertEqual(Question.objects.count(), 2)
