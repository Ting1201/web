import secrets
import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .forms import LoginForm, PasswordResetForm, RegisterForm
from .models import UserProfile


def register(request):
    """学生注册。"""
    if request.user.is_authenticated:
        return redirect("home")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "注册成功，请登录。")
        return redirect("accounts:login")
    return render(request, "accounts/register.html", {"form": form})


def login_view(request):
    """支持用户名、邮箱或手机号登录，并安全处理 next 参数。"""
    if request.user.is_authenticated:
        return redirect("home")

    next_url = request.POST.get("next") or request.GET.get("next")
    form = LoginForm(request=request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.get_user())
        if next_url and url_has_allowed_host_and_scheme(
            next_url,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            return redirect(next_url)
        return redirect("home")
    return render(request, "accounts/login.html", {"form": form, "next": next_url or ""})


def password_reset(request):
    """开发模式验证码重置密码流程。"""
    reset_data = request.session.get("password_reset", {})
    form = PasswordResetForm(
        request.POST or None,
        initial={"phone": request.POST.get("phone", reset_data.get("phone", ""))},
    )

    if request.method == "POST" and request.POST.get("action") == "send_code":
        phone = request.POST.get("phone", "").strip()
        profile = UserProfile.objects.select_related("user").filter(phone=phone).first()
        if not phone:
            form.add_error("phone", "请输入手机号。")
        elif not profile:
            form.add_error("phone", "该手机号未绑定账号。")
        else:
            code = f"{secrets.randbelow(1_000_000):06d}"
            request.session["password_reset"] = {
                "user_id": profile.user_id,
                "phone": phone,
                "code": code,
                "expires": time.time() + getattr(settings, "PASSWORD_RESET_CODE_TTL_SECONDS", 300),
            }
            messages.info(request, f"开发模式验证码：{code}")
            form = PasswordResetForm(initial={"phone": phone})
        return render(request, "accounts/password_reset.html", {"form": form})

    if request.method == "POST" and form.is_valid():
        reset_data = request.session.get("password_reset", {})
        if not reset_data:
            form.add_error(None, "请先获取验证码。")
        elif reset_data.get("expires", 0) < time.time():
            request.session.pop("password_reset", None)
            form.add_error(None, "验证码已过期，请重新获取。")
        elif form.cleaned_data["phone"] != reset_data.get("phone"):
            form.add_error("phone", "手机号与获取验证码时不一致。")
        elif form.cleaned_data["code"] != reset_data.get("code"):
            form.add_error("code", "验证码不正确。")
        else:
            user = User.objects.filter(pk=reset_data.get("user_id")).first()
            if not user:
                form.add_error(None, "账号不存在，请联系管理员。")
            else:
                user.set_password(form.cleaned_data["new_password1"])
                user.save(update_fields=["password"])
                request.session.pop("password_reset", None)
                messages.success(request, "密码已重置，请使用新密码登录。")
                return redirect("accounts:login")
    return render(request, "accounts/password_reset.html", {"form": form})


@require_POST
@login_required
def logout_view(request):
    logout(request)
    return redirect("accounts:login")
