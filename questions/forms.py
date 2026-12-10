from django import forms

from .models import Question
from study_groups.models import StudyGroup


class QuestionForm(forms.ModelForm):
    """发布和编辑问题表单。"""

    class Meta:
        model = Question
        fields = ("group", "title", "knowledge_point", "content")
        widgets = {
            "content": forms.Textarea(attrs={"rows": 6}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        # 只展示当前用户已加入的小组
        self.fields["group"].empty_label = "请选择所属小组"
        if user is not None:
            group_ids = user.group_memberships.values_list("group_id", flat=True)
            self.fields["group"].queryset = StudyGroup.objects.filter(id__in=group_ids)

    def clean_title(self):
        title = self.cleaned_data["title"].strip()
        if len(title) < 5:
            raise forms.ValidationError("问题标题至少需要 5 个字符。")
        return title


class QuestionSearchForm(forms.Form):
    """问题关键字和知识点筛选表单。"""

    keyword = forms.CharField(label="关键字", max_length=100, required=False)
    knowledge_point = forms.CharField(label="知识点", max_length=100, required=False)
    status = forms.ChoiceField(
        label="状态",
        required=False,
        choices=(("", "全部"), *Question.Status.choices),
    )

    def clean_keyword(self):
        return self.cleaned_data["keyword"].strip()
