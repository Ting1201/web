from django import forms

from common.permissions import is_teacher
from study_groups.models import StudyGroup

from .models import Question


def visible_groups(user):
    """返回当前用户可选的小组：教师可见全部，学生只可见自己已加入的小组。

    表单与视图共用同一口径，避免出现“表单能选、视图又拒绝”的不一致。
    """
    if user is None or not getattr(user, "is_authenticated", False):
        return StudyGroup.objects.none()
    if is_teacher(user):
        return StudyGroup.objects.all()
    group_ids = user.group_memberships.values_list("group_id", flat=True).distinct()
    return StudyGroup.objects.filter(id__in=group_ids)


class QuestionForm(forms.ModelForm):
    """发布和编辑问题表单：小组必须是当前用户有权发布的小组。"""

    class Meta:
        model = Question
        fields = ("group", "title", "knowledge_point", "content")
        widgets = {
            "group": forms.Select(),
            "title": forms.TextInput(
                attrs={
                    "placeholder": "请输入问题标题，例如：二分查找边界条件怎么确定",
                    "maxlength": 200,
                }
            ),
            "knowledge_point": forms.TextInput(
                attrs={
                    "placeholder": "例如：二分查找、时间复杂度",
                    "maxlength": 100,
                }
            ),
            "content": forms.Textarea(
                attrs={
                    "rows": 8,
                    "placeholder": "请描述问题、已经尝试的方法以及遇到的困难",
                }
            ),
        }
        error_messages = {
            "group": {"invalid_choice": "请选择你已加入的学习小组。"},
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["group"].empty_label = "请选择所属小组"
        if user is not None and getattr(user, "is_authenticated", False):
            self.fields["group"].queryset = visible_groups(user)

        # 显式声明必填项，避免依赖模型字段的隐式推断。
        self.fields["group"].required = True
        self.fields["title"].required = True
        self.fields["content"].required = True
        self.fields["knowledge_point"].required = False

    def clean_title(self):
        title = self.cleaned_data["title"].strip()
        if len(title) < 5:
            raise forms.ValidationError("问题标题至少需要 5 个字符。")
        return title

    def clean_knowledge_point(self):
        return (self.cleaned_data.get("knowledge_point") or "").strip()

    def clean_content(self):
        content = self.cleaned_data["content"].strip()
        if len(content) < 5:
            raise forms.ValidationError("问题详情至少需要 5 个字符。")
        return content


class QuestionSearchForm(forms.Form):
    """问题检索表单：关键字 + 小组 + 知识点 + 状态。

    同时兼容两种查询参数写法：
    - 站内搜索框：?keyword=...&group=<id>
    - 设计文档示例：?q=...&group_id=<id>
    """

    keyword = forms.CharField(
        label="关键字",
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "搜索问题标题或内容"}),
    )
    group = forms.ChoiceField(
        label="学习小组",
        required=False,
        choices=[("", "全部小组")],
        widget=forms.Select(),
    )
    knowledge_point = forms.CharField(
        label="知识点",
        max_length=100,
        required=False,
    )
    status = forms.ChoiceField(
        label="状态",
        required=False,
        choices=(("", "全部状态"), *Question.Status.choices),
    )

    def __init__(self, *args, user=None, **kwargs):
        # QueryDict 不可变，先复制一份再补上兼容参数。
        data = args[0].copy() if args and args[0] is not None else None
        if data is not None:
            if not data.get("keyword") and data.get("q"):
                data["keyword"] = data.get("q", "")[:100]
            if not data.get("group") and data.get("group_id"):
                data["group"] = data.get("group_id")
            args = (data,) + args[1:]

        super().__init__(*args, **kwargs)

        # 小组下拉只包含用户有权看到的小组，防止通过筛选参数探测其他小组。
        if user is not None and getattr(user, "is_authenticated", False):
            self.fields["group"].choices = [("", "全部小组")] + [
                (str(group.pk), group.title) for group in visible_groups(user)
            ]

    def clean_keyword(self):
        return (self.cleaned_data.get("keyword") or "").strip()

    def clean_knowledge_point(self):
        return (self.cleaned_data.get("knowledge_point") or "").strip()

    def clean_group(self):
        value = self.cleaned_data.get("group")
        return int(value) if str(value).isdigit() else None
