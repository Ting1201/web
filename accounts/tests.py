from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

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
    def setUp(self):
        self.user = User.objects.create_user(username="student1", password="OldPass123")
        self.user.profile.phone = "13800138000"
        self.user.profile.save(update_fields=["phone"])

    def test_send_code_and_reset_password(self):
        response = self.client.post(
            reverse("accounts:password_reset"),
            {"action": "send_code", "phone": "13800138000"},
        )
        self.assertEqual(response.status_code, 200)
        reset_data = self.client.session["password_reset"]
        response = self.client.post(
            reverse("accounts:password_reset"),
            {
                "phone": "13800138000",
                "code": reset_data["code"],
                "new_password1": "NewStrongPass456",
                "new_password2": "NewStrongPass456",
            },
        )
        self.assertRedirects(response, reverse("accounts:login"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("NewStrongPass456"))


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
