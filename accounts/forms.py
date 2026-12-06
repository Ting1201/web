import re

from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db.models import Q

from .models import UserProfile


class RegisterForm(UserCreationForm):
    """学生注册表单。"""

    display_name = forms.CharField(label="显示名称", max_length=50)
    phone = forms.CharField(label="手机号", max_length=20)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "display_name", "phone")

    def clean_display_name(self):
        display_name = self.cleaned_data["display_name"].strip()
        if not display_name:
            raise forms.ValidationError("请输入显示名称。")
        return display_name

    def clean_phone(self):
        phone = re.sub(r"\s+", "", self.cleaned_data["phone"])
        if not re.fullmatch(r"1\d{10}", phone):
            raise forms.ValidationError("请输入 11 位手机号。")
        if UserProfile.objects.filter(phone=phone).exists():
            raise forms.ValidationError("该手机号已被使用。")
        return phone

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            # UserProfile 由 accounts.signals 自动创建。
            user.profile.display_name = self.cleaned_data["display_name"]
            user.profile.phone = self.cleaned_data["phone"]
            user.profile.save(update_fields=["display_name", "phone"])
        return user


class LoginForm(forms.Form):
    """支持用户名、邮箱或手机号登录。"""

    identifier = forms.CharField(label="手机号 / 邮箱", max_length=254)
    password = forms.CharField(label="密码", strip=False, widget=forms.PasswordInput)

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned_data = super().clean()
        identifier = cleaned_data.get("identifier", "").strip()
        password = cleaned_data.get("password")
        if not identifier or not password:
            return cleaned_data

        user = (
            User.objects.filter(
                Q(username__iexact=identifier)
                | Q(email__iexact=identifier)
                | Q(profile__phone=identifier)
            )
            .select_related("profile")
            .first()
        )
        username = user.username if user else identifier
        self.user_cache = authenticate(
            self.request,
            username=username,
            password=password,
        )
        if self.user_cache is None:
            raise forms.ValidationError("登录信息不正确，请检查帐号和密码。")
        if not self.user_cache.is_active:
            raise forms.ValidationError("该账号已停用。")
        return cleaned_data

    def get_user(self):
        return self.user_cache


class PasswordResetForm(forms.Form):
    """本地开发模式的验证码重置密码表单。"""

    phone = forms.CharField(label="手机号", max_length=20)
    code = forms.CharField(label="短信验证码", max_length=6)
    new_password1 = forms.CharField(label="新密码", strip=False, widget=forms.PasswordInput)
    new_password2 = forms.CharField(label="确认新密码", strip=False, widget=forms.PasswordInput)

    def clean_phone(self):
        phone = re.sub(r"\s+", "", self.cleaned_data["phone"])
        if not re.fullmatch(r"1\d{10}", phone):
            raise forms.ValidationError("请输入 11 位手机号。")
        return phone

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get("new_password1")
        password2 = cleaned_data.get("new_password2")
        if password1 and password2 and password1 != password2:
            self.add_error("new_password2", "两次输入的密码不一致。")
        if password1:
            try:
                validate_password(password1)
            except ValidationError as exc:
                self.add_error("new_password1", exc)
        return cleaned_data
