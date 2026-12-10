from django.test import TestCase

from django.contrib.auth.models import User
from django.urls import reverse

from answers.models import Answer
from questions.models import Question
from study_groups.models import GroupMember, StudyGroup


class CoreWorkflowSmokeTest(TestCase):
    """验证当前骨架的核心流程：注册、小组、提问、回答、采纳。"""

    def test_register_group_question_answer_and_accept(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "student1",
                "display_name": "学生一",
                "phone": "13800138000",
                "password1": "StrongPass123",
                "password2": "StrongPass123",
            },
        )
        self.assertEqual(response.status_code, 302)
        user = User.objects.get(username="student1")
        self.assertEqual(user.profile.role, "student")

        self.client.force_login(user)
        group = StudyGroup.objects.create(title="测试小组", creator=user, max_num=10)
        GroupMember.objects.create(
            group=group,
            user=user,
            role="leader",
        )

        response = self.client.post(
            reverse("questions:create"),
            {
                "group": group.pk,
                "title": "Django 路由如何配置？",
                "knowledge_point": "URL 路由",
                "content": "请问项目总路由如何包含业务 App？",
            },
        )
        self.assertEqual(response.status_code, 302)
        question = Question.objects.get(group=group)
        self.assertEqual(question.status, Question.Status.PENDING)

        answer = Answer.objects.create(
            question=question,
            author=user,
            content="在项目 urls.py 中使用 include 即可。",
        )
        response = self.client.post(
            reverse("questions:accept_answer", args=[question.pk, answer.pk])
        )
        self.assertEqual(response.status_code, 302)
        question.refresh_from_db()
        answer.refresh_from_db()
        self.assertEqual(question.status, Question.Status.RESOLVED)
        self.assertTrue(answer.is_accepted)

# Create your tests here.
