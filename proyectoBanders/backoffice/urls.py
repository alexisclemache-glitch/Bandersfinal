from django.urls import path

from . import views

app_name = "backoffice"

urlpatterns = [
    path("", views.index, name="index"),
    path(
        "solicitud-eliminacion/<int:pk>/<str:decision>/",
        views.review_deletion_request,
        name="review_deletion_request",
    ),
    path("colaborador/<int:pk>/actualizar/", views.update_collaborator, name="update_collaborator"),
    path("colaborador/<int:pk>/restablecer-clave/", views.send_password_reset, name="send_password_reset"),
    path("colaborador/<int:pk>/restablecer-mfa/", views.reset_mfa, name="reset_mfa"),
]
