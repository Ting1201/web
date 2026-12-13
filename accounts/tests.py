import time
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts import views as accounts_views

from .models import UserProfile


class RegistrationTests(TestCase):
    def test_register_creates_student_profile(self):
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
        self.assertRedirects(response, reverse("accounts:login"))
        user = User.objects.get(username="student1")
        self.assertEqual(user.profile.role, UserProfile.Role.STUDENT)
        self.assertEqual(user.profile.display_name, "学生一")
        self.assertEqual(user.profile.phone, "13800138000")

    def test_duplicate_phone_rejected(self):
        first = User.objects.create_user(username="first", password="StrongPass123")
        first.profile.phone = "13800138000"
        first.profile.save(update_fields=["phone"])
        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "second",
                "display_name": "学生二",
                "phone": "13800138000",
                "password1": "StrongPass123",
                "password2": "StrongPass123",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "该手机号已被使用")
        self.assertFalse(User.objects.filter(username="second").exists())

    def test_password_mismatch_rejected(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "student3",
                "display_name": "学生三",
                "phone": "13900139000",
                "password1": "StrongPass123",
                "password2": "AnotherPass456",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="student3").exists())


class LoginTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="student1",
            email="student1@example.com",
            password="StrongPass123",
        )
        self.user.profile.phone = "13800138000"
        self.user.profile.save(update_fields=["phone"])

    def test_login_with_phone(self):
        response = self.client.post(
            reverse("accounts:login"),
            {"identifier": "13800138000", "password": "StrongPass123"},
        )
        self.assertRedirects(response, reverse("home"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)

    def test_external_next_is_ignored(self):
        response = self.client.post(
            reverse("accounts:login"),
            {
                "identifier": "student1",
                "password": "StrongPass123",
                "next": "https://evil.example/",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("home"))

    def test_internal_next_is_allowed(self):
        response = self.client.post(
            reverse("accounts:login"),
            {
                "identifier": "student1",
                "password": "StrongPass123",
                "next": reverse("questions:list"),
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("questions:list"))


class PasswordResetTests(TestCase):
    """密码重置流程的安全性测试。

    验证码不再以明文出现在会话或页面中，测试通过拦截投递通道获取验证码，
    这样既能量化验证流程，又不会依赖任何泄露途径。
    """

    def setUp(self):
        # 限流状态存在缓存里，跨用例会互相干扰，必须清空。
        cache.clear()
        self.user = User.objects.create_user(username="student1", password="OldPass123")
        self.user.profile.phone = "13800138000"
        self.user.profile.save(update_fields=["phone"])

    def _send_code(self, phone="13800138000"):
        """请求验证码，返回 (响应, 投递通道收到的验证码或 None)。"""
        captured = {}
        real_deliver = accounts_views._deliver_code

        def spy(request, phone_number, code):
            captured["code"] = code
            return real_deliver(request, phone_number, code)

        with patch("accounts.views._deliver_code", side_effect=spy):
            response = self.client.post(
                reverse("accounts:password_reset"),
                {"action": "send_code", "phone": phone},
            )
        return response, captured.get("code")

    def _submit(self, code, phone="13800138000", password="NewStrongPass456"):
        return self.client.post(
            reverse("accounts:password_reset"),
            {
                "phone": phone,
                "code": code,
                "new_password1": password,
                "new_password2": password,
            },
        )

    # 1. 正常流程
    def test_send_code_and_reset_password(self):
        response, code = self._send_code()
        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(code, "验证码应通过投递通道下发")

        response = self._submit(code)
        self.assertRedirects(response, reverse("accounts:login"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("NewStrongPass456"))
        self.assertNotIn("password_reset", self.client.session)

    # 2. 错误验证码不能重置密码
    def test_wrong_code_does_not_reset_password(self):
        _, code = self._send_code()
        wrong = "000000" if code != "000000" else "111111"
        response = self._submit(wrong)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "验证码不正确")
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("OldPass123"))

    # 3. 过期验证码不能使用
    def test_expired_code_rejected(self):
        _, code = self._send_code()
        session = self.client.session
        state = session["password_reset"]
        state["expires"] = time.time() - 1
        session["password_reset"] = state
        session.save()

        response = self._submit(code)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "验证码已过期")
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("OldPass123"))

    # 4. 已使用验证码不能重复使用
    def test_used_code_cannot_be_reused(self):
        _, code = self._send_code()
        self.assertRedirects(self._submit(code), reverse("accounts:login"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("NewStrongPass456"))

        response = self._submit(code, password="AnotherPass789")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "请先获取验证码")
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("NewStrongPass456"))

    # 5. 超过发送频率限制
    def test_send_rate_limit(self):
        _, first_code = self._send_code()
        self.assertIsNotNone(first_code)

        response, second_code = self._send_code()
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "过于频繁")
        self.assertIsNone(second_code, "限流期间不应再次下发验证码")

    # 6. 超过错误尝试次数限制
    def test_verify_attempt_limit(self):
        with self.settings(PASSWORD_RESET_MAX_VERIFY_ATTEMPTS=3):
            _, code = self._send_code()
            wrong = "000000" if code != "000000" else "111111"

            first = self._submit(wrong)
            self.assertContains(first, "还可尝试 2 次")

            self._submit(wrong)
            third = self._submit(wrong)
            # 第三次达到上限，验证码立即作废
            self.assertContains(third, "错误次数过多")
            self.assertNotIn("password_reset", self.client.session)

            # 作废后即使输入正确验证码也不再放行
            response = self._submit(code)
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "请先获取验证码")
            self.user.refresh_from_db()
            self.assertTrue(self.user.check_password("OldPass123"))

    # 7. 页面和响应不泄露验证码
    @override_settings(DEBUG=False)
    def test_code_not_exposed_in_response(self):
        self.assertFalse(settings.DEBUG)
        with self.assertLogs("accounts.views", level="WARNING") as logs:
            response, code = self._send_code()
        self.assertIsNotNone(code)

        content = response.content.decode()
        self.assertNotIn(code, content)
        self.assertNotIn("开发模式验证码", content)
        self.assertNotIn("验证码：", content)
        self.assertContains(response, "如果该手机号已绑定账号")

        # 日志同样不能出现验证码
        log_output = "\n".join(logs.output)
        self.assertNotIn(code, log_output)
        self.assertIn("138****8000", log_output)

    # 8. 未获取验证码不能绕过
    def test_cannot_reset_without_requesting_code(self):
        response = self._submit("123456")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "请先获取验证码")
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("OldPass123"))

    # 8b. 只凭他人手机号不能改密码
    def test_cannot_reset_other_user_by_phone_only(self):
        victim = User.objects.create_user(username="victim", password="VictimPass123")
        victim.profile.phone = "13900139000"
        victim.profile.save(update_fields=["phone"])

        response = self._submit("123456", phone="13900139000", password="HackedPass456")
        self.assertEqual(response.status_code, 200)
        victim.refresh_from_db()
        self.assertTrue(victim.check_password("VictimPass123"))

    # 8c. 验证码与手机号绑定，不能挪用到其他账号
    def test_code_is_bound_to_phone(self):
        _, code = self._send_code()
        victim = User.objects.create_user(username="victim", password="VictimPass123")
        victim.profile.phone = "13900139000"
        victim.profile.save(update_fields=["phone"])

        response = self._submit(code, phone="13900139000", password="HackedPass456")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "不一致")
        victim.refresh_from_db()
        self.assertTrue(victim.check_password("VictimPass123"))

    # 9. 账号枚举：已注册与未注册手机号提示一致
    @override_settings(DEBUG=False)
    def test_unknown_phone_response_matches_known_phone(self):
        known = self.client.post(
            reverse("accounts:password_reset"),
            {"action": "send_code", "phone": "13800138000"},
        )
        unknown = self.client.post(
            reverse("accounts:password_reset"),
            {"action": "send_code", "phone": "13700137000"},
        )
        self.assertEqual(known.status_code, unknown.status_code)
        self.assertContains(known, "如果该手机号已绑定账号")
        self.assertContains(unknown, "如果该手机号已绑定账号")
        for leaked in ("未绑定", "不存在", "该手机号未"):
            self.assertNotContains(known, leaked)
            self.assertNotContains(unknown, leaked)


class RoleAccessTests(TestCase):
    def test_student_cannot_open_teacher_dashboard(self):
        user = User.objects.create_user(username="student", password="StrongPass123")
        self.client.force_login(user)
        response = self.client.get(reverse("dashboard:teacher"))
        self.assertEqual(response.status_code, 403)

    def test_teacher_and_superuser_can_open_dashboard(self):
        teacher = User.objects.create_user(username="teacher", password="StrongPass123")
        teacher.profile.role = UserProfile.Role.TEACHER
        teacher.profile.save(update_fields=["role"])
        self.client.force_login(teacher)
        self.assertEqual(self.client.get(reverse("dashboard:teacher")).status_code, 200)

        self.client.logout()
        admin = User.objects.create_superuser(
            username="admin",
            email="admin@example.com",
            password="StrongPass123",
        )
        self.client.force_login(admin)
        self.assertEqual(self.client.get(reverse("dashboard:teacher")).status_code, 200)
