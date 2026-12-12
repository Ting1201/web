from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from answers.models import Answer
from study_groups.models import GroupMember, StudyGroup

from .models import Question


class QuestionPermissionTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner", password="StrongPass123")
        self.member = User.objects.create_user(username="member", password="StrongPass123")
        self.outsider = User.objects.create_user(username="outsider", password="StrongPass123")
        self.group = StudyGroup.objects.create(
            title="数据结构互助组", creator=self.owner, max_num=10
        )
        GroupMember.objects.create(group=self.group, user=self.owner, role="leader")
        GroupMember.objects.create(group=self.group, user=self.member, role="member")
        self.question = Question.objects.create(
            group=self.group,
            author=self.owner,
            title="二分查找边界条件怎么写？",
            knowledge_point="二分查找",
            content="请解释 left <= right 和 left < right 的区别。",
        )

    def test_outsider_cannot_see_question_in_list_or_detail(self):
        self.client.force_login(self.outsider)
        list_response = self.client.get(reverse("questions:list"))
        self.assertNotContains(list_response, self.question.title)
        detail_response = self.client.get(reverse("questions:detail", args=[self.question.pk]))
        self.assertEqual(detail_response.status_code, 403)

    def test_outsider_cannot_answer_or_like(self):
        answer = Answer.objects.create(
            question=self.question,
            author=self.member,
            content="因为两种写法对应的搜索区间不同。",
        )
        self.client.force_login(self.outsider)
        create_response = self.client.post(
            reverse("answers:create", args=[self.question.pk]),
            {"content": "越权回答内容"},
        )
        self.assertEqual(create_response.status_code, 403)
        like_response = self.client.post(reverse("answers:like", args=[answer.pk]))
        self.assertEqual(like_response.status_code, 403)
        self.assertEqual(answer.likes.count(), 0)

    def test_only_owner_can_accept_answer(self):
        answer = Answer.objects.create(
            question=self.question,
            author=self.member,
            content="我建议使用闭区间写法。",
        )
        self.client.force_login(self.member)
        response = self.client.post(
            reverse("questions:accept_answer", args=[self.question.pk, answer.pk])
        )
        self.assertEqual(response.status_code, 403)
        self.question.refresh_from_db()
        self.assertEqual(self.question.status, Question.Status.PENDING)

        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("questions:accept_answer", args=[self.question.pk, answer.pk])
        )
        self.assertEqual(response.status_code, 302)
        self.question.refresh_from_db()
        answer.refresh_from_db()
        self.assertEqual(self.question.status, Question.Status.RESOLVED)
        self.assertTrue(answer.is_accepted)

    def test_resolved_question_cannot_be_reaccepted_but_member_can_append(self):
        answer = Answer.objects.create(
            question=self.question,
            author=self.member,
            content="采用闭区间写法。",
        )
        self.client.force_login(self.owner)
        self.client.post(reverse("questions:accept_answer", args=[self.question.pk, answer.pk]))
        second = self.client.post(
            reverse("questions:accept_answer", args=[self.question.pk, answer.pk])
        )
        self.assertEqual(second.status_code, 302)
        self.question.refresh_from_db()
        self.assertEqual(self.question.status, Question.Status.RESOLVED)

        self.client.force_login(self.member)
        response = self.client.post(
            reverse("answers:create", args=[self.question.pk]),
            {"content": "解决后继续回答"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.question.answers.count(), 2)
        appended = self.question.answers.exclude(pk=answer.pk).first()
        self.assertFalse(appended.is_accepted)

    def test_accepted_answer_cannot_be_deleted(self):
        answer = Answer.objects.create(
            question=self.question,
            author=self.member,
            content="这是最佳答案。",
        )
        self.client.force_login(self.owner)
        self.client.post(reverse("questions:accept_answer", args=[self.question.pk, answer.pk]))
        self.client.force_login(self.member)
        response = self.client.post(reverse("answers:delete", args=[answer.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Answer.objects.filter(pk=answer.pk).exists())

    def test_member_can_create_question_in_joined_group(self):
        self.client.force_login(self.member)
        response = self.client.post(
            reverse("questions:create"),
            {
                "group": self.group.pk,
                "title": "新的问题标题",
                "knowledge_point": "基础",
                "content": "这是一个新的问题。",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Question.objects.filter(author=self.member).exists())
