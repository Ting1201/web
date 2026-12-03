from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User


class RegisterForm(UserCreationForm):
    """学生注册表单。

    TODO:
    1. 增加学号、班级等业务字段。
    2. 完成用户名、学号唯一性校验。
    3. 教师账号通过管理员后台设置，不开放自助注册。
    """

    display_name = forms.CharField(label="显示名称", max_length=50)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "display_name")

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            # UserProfile 由 accounts.signals 自动创建。
            user.profile.display_name = self.cleaned_data["display_name"]
            user.profile.save(update_fields=["display_name"])
        return user
