from django import forms

from .models import StudyGroup, GroupApply


class GroupForm(forms.ModelForm):
    class Meta:
        model = StudyGroup
        fields = ["title", "intro", "max_num", "category"]
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "例如：数据结构期中互助组"}),
            "intro": forms.Textarea(attrs={"rows": 5, "placeholder": "介绍这个小组关注的课程、学习目标与活动安排"}),
            "max_num": forms.NumberInput(attrs={"min": 2, "placeholder": "例如：6"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # 分类允许不选，避免分类表为空时无法创建小组
        self.fields["category"].required = False
        self.fields["category"].empty_label = "未分类"

    def clean_title(self):
        title = (self.cleaned_data.get("title") or "").strip()
        if len(title) < 2:
            raise forms.ValidationError("小组名称至少 2 个字")
        return title

    def clean_max_num(self):
        max_num = self.cleaned_data.get("max_num")
        if max_num is None or max_num < 2:
            raise forms.ValidationError("最大人数至少为 2 人")
        return max_num


class ApplyMessageForm(forms.ModelForm):
    """加入申请表单：留言必填，用于组长判断是否适合加入。"""

    class Meta:
        model = GroupApply
        fields = ["message"]
        widgets = {
            "message": forms.Textarea(attrs={
                "rows": 3,
                "placeholder": "简单说明你的学习情况，例如：我在学 Django，想找人一起做项目",
            }),
        }

    def clean_message(self):
        message = (self.cleaned_data.get("message") or "").strip()
        if not message:
            raise forms.ValidationError("请填写申请理由，方便组长判断")
        if len(message) < 5:
            raise forms.ValidationError("申请理由太短了，请至少写 5 个字")
        if len(message) > 200:
            raise forms.ValidationError("申请理由最多 200 字")
        return message