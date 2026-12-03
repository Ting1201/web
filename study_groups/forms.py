from django import forms

from .models import StudyGroup


class StudyGroupForm(forms.ModelForm):
    """学习小组创建、编辑表单。"""

    class Meta:
        model = StudyGroup
        fields = ("name", "description")
        widgets = {
            "description": forms.Textarea(attrs={"rows": 5}),
        }

    def clean_name(self):
        # TODO: 增加敏感词、空白字符和重名校验提示。
        return self.cleaned_data["name"].strip()
