"""项目级公共视图。"""

from django.contrib.auth.decorators import login_required
from django.shortcuts import render


@login_required
def home(request):
    """项目首页。

    TODO:
    1. 查询当前用户加入的学习小组。
    2. 查询用户可以看到的最近问题。
    3. 统计本人待解决的问题数量。
    4. 教师登录后显示教师数据看板入口。
    """
    return render(request, "home.html")
