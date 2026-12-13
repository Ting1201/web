import logging
import re
import secrets
import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import User
from django.core.cache import cache
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .forms import LoginForm, PasswordResetForm, RegisterForm
from .models import UserProfile

logger = logging.getLogger(__name__)

# 会话中保存重置流程状态的键。状态只保存在服务端 session 里，客户端无法篡改。
PASSWORD_RESET_SESSION_KEY = "password_reset"
PASSWORD_RESET_CODE_LENGTH = 6
PHONE_PATTERN = re.compile(r"1\d{10}")


def _normalize_phone(raw_phone):
    """与 PasswordResetForm.clean_phone 保持一致的手机号归一化规则。"""
    return re.sub(r"\s+", "", raw_phone or "")


def _mask_phone(phone):
    """日志里只保留脱敏后的手机号。"""
    if len(phone) >= 7:
        return f"{phone[:3]}****{phone[-4:]}"
    return "***"


def _deliver_code(request, phone, code):
    """把验证码交给投递通道。

    本项目没有接入真实短信网关，因此：
    - DEBUG 模式：把验证码显示在页面上，便于本地开发与课堂演示；
    - 非 DEBUG 模式（生产）：只记录一条不含验证码的告警日志。

    生产环境必须在此处接入短信服务，验证码只能通过短信等带外通道送达。
    """
    if settings.DEBUG:
        messages.info(request, f"开发模式验证码：{code}")
    else:
        logger.warning(
            "密码重置验证码已生成但未发送：未配置短信通道（phone=%s）", _mask_phone(phone)
        )


def _send_slot_key(phone):
    return f"accounts:pwreset:send:{phone}"


def _consume_send_slot(phone):
    """按手机号做发送频率限制，返回 (是否允许发送, 需要等待的秒数)。

    限制分两层：两次发送之间的冷却时间，以及滑动窗口内的发送总次数。
    以手机号为键，未注册手机号同样受限，避免通过限流行为区分账号是否存在。
    """
    cooldown = int(getattr(settings, "PASSWORD_RESET_RESEND_COOLDOWN_SECONDS", 60))
    window = int(getattr(settings, "PASSWORD_RESET_SEND_WINDOW_SECONDS", 3600))
    max_sends = int(getattr(settings, "PASSWORD_RESET_MAX_SENDS_PER_WINDOW", 5))

    key = _send_slot_key(phone)
    now = time.time()
    state = cache.get(key)
    if not state:
        state = {"last": 0.0, "count": 0, "window_start": now}

    if now - state["window_start"] >= window:
        state = {"last": state["last"], "count": 0, "window_start": now}

    wait_seconds = cooldown - (now - state["last"])
    if wait_seconds > 0:
        return False, int(wait_seconds) + 1

    if state["count"] >= max_sends:
        return False, max(1, int(window - (now - state["window_start"])) + 1)

    state["last"] = now
    state["count"] += 1
    cache.set(key, state, window)
    return True, 0


def _verify_code(code, reset_state):
    """校验验证码。会话里只保存哈希，不保存明文。"""
    code_hash = reset_state.get("code_hash")
    if not code_hash:
        return False
    return check_password(code, code_hash)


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
    """通过手机号验证码重置密码。

    安全约束：
    1. 验证码只在服务端会话中保存哈希，明文只交给投递通道；
    2. 验证码有有效期，成功使用后立即失效；
    3. 发送按手机号限流，校验有错误次数上限；
    4. 无论手机号是否已注册，页面提示保持一致，避免账号枚举。
    """
    ttl_seconds = int(getattr(settings, "PASSWORD_RESET_CODE_TTL_SECONDS", 300))
    max_attempts = int(getattr(settings, "PASSWORD_RESET_MAX_VERIFY_ATTEMPTS", 5))

    reset_state = request.session.get(PASSWORD_RESET_SESSION_KEY) or {}
    form = PasswordResetForm(
        request.POST or None,
        initial={"phone": request.POST.get("phone", reset_state.get("phone", ""))},
    )

    if request.method == "POST" and request.POST.get("action") == "send_code":
        phone = _normalize_phone(request.POST.get("phone"))
        if not PHONE_PATTERN.fullmatch(phone):
            form.add_error("phone", "请输入 11 位手机号。")
            return render(request, "accounts/password_reset.html", {"form": form})

        allowed, wait_seconds = _consume_send_slot(phone)
        if not allowed:
            form.add_error("phone", f"验证码请求过于频繁，请 {wait_seconds} 秒后再试。")
            return render(request, "accounts/password_reset.html", {"form": form})

        # 停用账号与不存在的手机号同等处理，避免泄露账号状态。
        profile = (
            UserProfile.objects.select_related("user")
            .filter(phone=phone, user__is_active=True)
            .first()
        )
        if profile is not None:
            code = f"{secrets.randbelow(10 ** PASSWORD_RESET_CODE_LENGTH):0{PASSWORD_RESET_CODE_LENGTH}d}"
            request.session[PASSWORD_RESET_SESSION_KEY] = {
                "user_id": profile.user_id,
                "phone": phone,
                "code_hash": make_password(code),
                "expires": time.time() + ttl_seconds,
                "attempts": 0,
            }
            _deliver_code(request, phone, code)
        else:
            request.session.pop(PASSWORD_RESET_SESSION_KEY, None)

        # 统一提示语：不区分手机号是否存在。
        messages.info(request, "如果该手机号已绑定账号，验证码将发送到该手机号。")
        form = PasswordResetForm(initial={"phone": phone})
        return render(request, "accounts/password_reset.html", {"form": form})

    if request.method == "POST" and form.is_valid():
        reset_state = request.session.get(PASSWORD_RESET_SESSION_KEY) or {}
        phone = form.cleaned_data["phone"]
        code = form.cleaned_data["code"]

        if not reset_state:
            form.add_error(None, "请先获取验证码。")
        elif reset_state.get("expires", 0) <= time.time():
            request.session.pop(PASSWORD_RESET_SESSION_KEY, None)
            form.add_error(None, "验证码已过期，请重新获取。")
        elif reset_state.get("attempts", 0) >= max_attempts:
            request.session.pop(PASSWORD_RESET_SESSION_KEY, None)
            form.add_error(None, "验证码错误次数过多，请重新获取。")
        elif phone != reset_state.get("phone"):
            form.add_error("phone", "手机号与获取验证码时不一致。")
        elif not _verify_code(code, reset_state):
            attempts = reset_state.get("attempts", 0) + 1
            if attempts >= max_attempts:
                request.session.pop(PASSWORD_RESET_SESSION_KEY, None)
                form.add_error(None, "验证码错误次数过多，请重新获取。")
            else:
                reset_state["attempts"] = attempts
                request.session[PASSWORD_RESET_SESSION_KEY] = reset_state
                form.add_error(
                    "code", f"验证码不正确，还可尝试 {max_attempts - attempts} 次。"
                )
        else:
            user = User.objects.filter(pk=reset_state.get("user_id"), is_active=True).first()
            if user is None:
                request.session.pop(PASSWORD_RESET_SESSION_KEY, None)
                form.add_error(None, "账号不可用，请联系管理员。")
            else:
                user.set_password(form.cleaned_data["new_password1"])
                user.save(update_fields=["password"])
                # 一次性使用：无论后续是否还有请求，该验证码立即失效。
                request.session.pop(PASSWORD_RESET_SESSION_KEY, None)
                messages.success(request, "密码已重置，请使用新密码登录。")
                return redirect("accounts:login")
    return render(request, "accounts/password_reset.html", {"form": form})


@require_POST
@login_required
def logout_view(request):
    logout(request)
    return redirect("accounts:login")
