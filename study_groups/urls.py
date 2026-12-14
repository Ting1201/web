from django.urls import path

from . import views

app_name = "study_groups"

urlpatterns = [
    # 小组管理
    path("", views.group_list, name="list"),
    path("create/", views.group_create, name="create"),
    path("<int:pk>/", views.group_detail, name="detail"),
    path("<int:pk>/apply/", views.group_apply, name="join"),
    path("apply/<int:pk>/review/", views.apply_review, name="review"),
    # 成员管理
    path("<int:pk>/members/", views.member_list, name="members"),
    path("<int:pk>/quit/", views.group_quit, name="quit"),
    path("<int:pk>/transfer/", views.transfer_leader, name="transfer"),
    path("<int:pk>/dissolve/", views.dissolve_group, name="dissolve"),
]
