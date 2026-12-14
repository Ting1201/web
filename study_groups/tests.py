from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import StudyGroup, GroupMember, GroupApply


class JoinApplyFlowTests(TestCase):
    """加入申请与审核条件的测试。"""

    def setUp(self):
        self.leader = User.objects.create_user(username="leader", password="StrongPass123")
        self.applicant = User.objects.create_user(username="applicant", password="StrongPass123")
        self.other = User.objects.create_user(username="other", password="StrongPass123")
        self.group = StudyGroup.objects.create(
            title="Django 实践组", creator=self.leader, max_num=3,
        )
        GroupMember.objects.create(group=self.group, user=self.leader, role="leader")

    def _apply(self, user=None, message="我在学 Django，想一起做项目"):
        self.client.force_login(user or self.applicant)
        return self.client.post(
            reverse("study_groups:join", args=[self.group.pk]),
            {"message": message},
        )

    def test_apply_creates_pending_record(self):
        self._apply()
        apply_obj = GroupApply.objects.get(group=self.group, applicant=self.applicant)
        self.assertEqual(apply_obj.status, "pending")

    def test_empty_message_rejected(self):
        self._apply(message="   ")
        self.assertFalse(GroupApply.objects.filter(applicant=self.applicant).exists())

    def test_member_cannot_apply_again(self):
        self._apply(self.leader, "我是组长")
        self.assertFalse(GroupApply.objects.filter(applicant=self.leader).exists())

    def test_duplicate_pending_apply_blocked(self):
        self._apply()
        self._apply()
        self.assertEqual(
            GroupApply.objects.filter(group=self.group, applicant=self.applicant, status="pending").count(),
            1,
        )

    def test_full_group_rejects_apply(self):
        self.group.status = "full"
        self.group.save(update_fields=["status"])
        self._apply()
        self.assertFalse(GroupApply.objects.filter(applicant=self.applicant).exists())

    def test_only_leader_can_review(self):
        self._apply()
        apply_obj = GroupApply.objects.get(applicant=self.applicant)
        self.client.force_login(self.other)
        self.client.post(
            reverse("study_groups:review", args=[apply_obj.pk]),
            {"action": "pass", "note": ""},
        )
        apply_obj.refresh_from_db()
        self.assertEqual(apply_obj.status, "pending")
        self.assertFalse(
            GroupMember.objects.filter(group=self.group, user=self.applicant).exists()
        )

    def test_leader_pass_makes_member(self):
        self._apply()
        apply_obj = GroupApply.objects.get(applicant=self.applicant)
        self.client.force_login(self.leader)
        self.client.post(
            reverse("study_groups:review", args=[apply_obj.pk]),
            {"action": "pass", "note": "欢迎"},
        )
        apply_obj.refresh_from_db()
        self.assertEqual(apply_obj.status, "pass")
        self.assertTrue(
            GroupMember.objects.filter(group=self.group, user=self.applicant).exists()
        )

    def test_pass_when_full_is_auto_rejected(self):
        # 先把上限改成 1，小组已满，此时通过申请应被自动拒绝
        GroupMember.objects.create(group=self.group, user=self.other, role="member")
        self._apply()
        apply_obj = GroupApply.objects.get(applicant=self.applicant)
        self.group.max_num = 2
        self.group.save(update_fields=["max_num"])
        self.client.force_login(self.leader)
        self.client.post(
            reverse("study_groups:review", args=[apply_obj.pk]),
            {"action": "pass", "note": ""},
        )
        apply_obj.refresh_from_db()
        self.assertEqual(apply_obj.status, "reject")
        self.assertFalse(
            GroupMember.objects.filter(group=self.group, user=self.applicant).exists()
        )

    def test_review_twice_blocked(self):
        self._apply()
        apply_obj = GroupApply.objects.get(applicant=self.applicant)
        self.client.force_login(self.leader)
        self.client.post(reverse("study_groups:review", args=[apply_obj.pk]), {"action": "reject"})
        self.client.post(reverse("study_groups:review", args=[apply_obj.pk]), {"action": "pass"})
        apply_obj.refresh_from_db()
        self.assertEqual(apply_obj.status, "reject")


class LeaderManageTests(TestCase):
    """组长移交 / 解散 / 单人组长退出。"""

    def setUp(self):
        self.leader = User.objects.create_user(username="leader", password="StrongPass123")
        self.member = User.objects.create_user(username="member", password="StrongPass123")
        self.group = StudyGroup.objects.create(
            title="算法学习组", creator=self.leader, max_num=5,
        )
        GroupMember.objects.create(group=self.group, user=self.leader, role="leader")
        GroupMember.objects.create(group=self.group, user=self.member, role="member")

    def test_leader_with_members_cannot_quit(self):
        self.client.force_login(self.leader)
        self.client.post(reverse("study_groups:quit", args=[self.group.pk]))
        self.assertTrue(
            GroupMember.objects.filter(group=self.group, user=self.leader).exists()
        )

    def test_member_can_quit(self):
        self.client.force_login(self.member)
        self.client.post(reverse("study_groups:quit", args=[self.group.pk]))
        self.assertFalse(
            GroupMember.objects.filter(group=self.group, user=self.member).exists()
        )

    def test_solo_leader_quit_dissolves_group(self):
        GroupMember.objects.filter(group=self.group, user=self.member).delete()
        self.client.force_login(self.leader)
        self.client.post(reverse("study_groups:quit", args=[self.group.pk]))
        self.group.refresh_from_db()
        self.assertEqual(self.group.status, "closed")
        self.assertEqual(self.group.members.count(), 0)

    def test_transfer_leader(self):
        target = GroupMember.objects.get(group=self.group, user=self.member)
        self.client.force_login(self.leader)
        self.client.post(
            reverse("study_groups:transfer", args=[self.group.pk]),
            {"member_id": target.pk},
        )
        self.group.refresh_from_db()
        self.assertEqual(self.group.creator_id, self.member.id)
        self.assertEqual(
            GroupMember.objects.get(group=self.group, user=self.member).role, "leader"
        )
        self.assertEqual(
            GroupMember.objects.get(group=self.group, user=self.leader).role, "member"
        )

    def test_transfer_requires_leader(self):
        target = GroupMember.objects.get(group=self.group, user=self.leader)
        self.client.force_login(self.member)
        self.client.post(
            reverse("study_groups:transfer", args=[self.group.pk]),
            {"member_id": target.pk},
        )
        self.group.refresh_from_db()
        self.assertEqual(self.group.creator_id, self.leader.id)

    def test_dissolve_group(self):
        self.client.force_login(self.leader)
        self.client.post(reverse("study_groups:dissolve", args=[self.group.pk]))
        self.group.refresh_from_db()
        self.assertEqual(self.group.status, "closed")
        self.assertEqual(self.group.members.count(), 0)

    def test_dissolve_requires_leader(self):
        self.client.force_login(self.member)
        self.client.post(reverse("study_groups:dissolve", args=[self.group.pk]))
        self.group.refresh_from_db()
        self.assertEqual(self.group.status, "recruiting")

    def test_pending_review_badge_for_leader(self):
        GroupApply.objects.create(group=self.group, applicant=self.member, status="pending")
        self.client.force_login(self.leader)
        response = self.client.get(reverse("home"))
        self.assertEqual(response.context["pending_reviews"], 1)