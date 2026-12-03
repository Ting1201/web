from django.urls import path

from . import views

app_name = "answers"

urlpatterns = [
    path(
        "question/<int:question_pk>/create/",
        views.answer_create,
        name="create",
    ),
    path("<int:pk>/edit/", views.answer_edit, name="edit"),
    path("<int:pk>/delete/", views.answer_delete, name="delete"),
    path("<int:pk>/like/", views.answer_like, name="like"),
]
