"""账号模块路由。

TODO:
- 注册页：/accounts/register/
- 登录页：/accounts/login/
- 退出：/accounts/logout/（仅 POST）
"""

from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("register/", views.register, name="register"),
    path("login/", views.login_view, name="login"),
    path("password-reset/", views.password_reset, name="password_reset"),
    path("logout/", views.logout_view, name="logout"),
]
