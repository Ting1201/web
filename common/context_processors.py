"""全站可用的模板上下文。"""

from django.utils import timezone

def greeting(request):
    """按当前时间返回问候语，供导航/首页标题使用。"""
    hour = timezone.localtime().hour
    if 5 <= hour < 9:
        text = "早上好"
    elif 9 <= hour < 12:
        text = "上午好"
    elif 12 <= hour < 14:
        text = "中午好"
    elif 14 <= hour < 18:
        text = "下午好"
    elif 18 <= hour < 23:
        text = "晚上好"
    else:
        text = "夜深了"
    return {"greeting": text}


def pending_reviews(request):
    """组长待办：等自己审核的入组申请数量，用于导航栏红点提醒。"""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {"pending_reviews": 0}

    from study_groups.models import GroupApply

    count = GroupApply.objects.filter(group__creator=user, status="pending").count()
    return {"pending_reviews": count}
