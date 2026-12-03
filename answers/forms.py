from django import forms

from .models import Answer


class AnswerForm(forms.ModelForm):
    """回答提交表单。"""

    class Meta:
        model = Answer
        fields = ("content",)
        widgets = {
            "content": forms.Textarea(
                attrs={"rows": 5, "placeholder": "写下你的解答或思路"}
            )
        }

    def clean_content(self):
        content = self.cleaned_data["content"].strip()
        if len(content) < 5:
            raise forms.ValidationError("回答内容至少需要 5 个字符。")
        return content
