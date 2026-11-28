import logging
from functools import wraps
from smtplib import SMTPException

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.sessions.models import Session
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from proyectoBanders.abogados.models import Perfil
from proyectoBanders.expedientes.models import Expediente
from proyectoBanders.pagos.models import Abono, Pago

from .forms import CollaboratorAdminForm
from .models import DeletionRequest

User = get_user_model()
logger = logging.getLogger(__name__)


def superuser_required(view_func):
    @wraps(view_func)
    @login_required
    def wrapped(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return wrapped


@superuser_required
def index(request):
    query = request.GET.get("q", "").strip()
    collaborators = User.objects.all().order_by("-date_joined")
    if query:
        collaborators = collaborators.filter(
            email__icontains=query
        ) | collaborators.filter(
            first_name__icontains=query
        ) | collaborators.filter(
            last_name__icontains=query
        )

    rows = []
    for user in collaborators:
        profile = Perfil.objects.filter(user=user).first()
        rows.append(
            {
                "user": user,
                "form": CollaboratorAdminForm(instance=user),
                "mfa_configured": bool(profile and profile.mfa_secret),
            }
        )
    return render(
        request,
        "backoffice/index.html",
        {
            "collaborator_rows": rows,
            "query": query,
            "pending_deletion_requests": DeletionRequest.objects.filter(
                status="pending"
            ).select_related("requester"),
            "reviewed_deletion_requests": DeletionRequest.objects.exclude(
                status="pending"
            ).select_related("requester", "reviewer")[:30],
        },
    )


@superuser_required
@require_POST
def review_deletion_request(request, pk, decision):
    if decision not in {"approve", "reject"}:
        raise PermissionDenied

    with transaction.atomic():
        deletion_request = get_object_or_404(
            DeletionRequest.objects.select_for_update(),
            pk=pk,
        )
        if deletion_request.status != "pending":
            messages.warning(request, "Esta solicitud ya fue atendida.")
            return redirect("backoffice:index")

        deletion_request.reviewer = request.user
        deletion_request.reviewed_at = timezone.now()

        if decision == "reject":
            deletion_request.status = "rejected"
            deletion_request.resolution_note = "Rechazada por el superusuario."
            result_message = "Solicitud de eliminación rechazada."
        else:
            target_models = {
                "expediente": Expediente,
                "abono": Abono,
                "pago": Pago,
            }
            target_model = target_models[deletion_request.target_type]
            try:
                target = target_model.objects.select_for_update().get(
                    pk=deletion_request.target_id
                )
            except target_model.DoesNotExist:
                deletion_request.status = "stale"
                deletion_request.resolution_note = "El registro ya no existe."
                result_message = "La solicitud quedó sin efecto: el registro ya no existe."
            else:
                target.delete()
                deletion_request.status = "approved"
                deletion_request.resolution_note = "Eliminada por aprobación del superusuario."
                result_message = "Eliminación aprobada y ejecutada."

        deletion_request.save(
            update_fields=[
                "status",
                "reviewer",
                "reviewed_at",
                "resolution_note",
            ]
        )

    messages.success(request, result_message)
    return redirect("backoffice:index")


@superuser_required
def update_collaborator(request, pk):
    if request.method != "POST":
        raise PermissionDenied

    collaborator = get_object_or_404(User, pk=pk)
    form = CollaboratorAdminForm(request.POST, instance=collaborator)
    if form.is_valid():
        if collaborator.is_superuser and not form.cleaned_data["is_active"]:
            another_active_superuser = User.objects.filter(
                is_superuser=True, is_active=True
            ).exclude(pk=collaborator.pk).exists()
            if not another_active_superuser:
                messages.error(
                    request,
                    "No se puede desactivar al último superusuario activo.",
                )
                return redirect("backoffice:index")

        form.save()
        messages.success(
            request,
            f"Se actualizaron los datos de {collaborator.get_full_name() or collaborator.email}.",
        )
    else:
        messages.error(request, "Revisa los datos del colaborador e inténtalo de nuevo.")
    return redirect("backoffice:index")


@superuser_required
def send_password_reset(request, pk):
    if request.method != "POST":
        raise PermissionDenied

    collaborator = get_object_or_404(User, pk=pk)
    form = PasswordResetForm(data={"email": collaborator.email})
    if not form.is_valid():
        messages.error(request, "No se pudo preparar el restablecimiento de contraseña.")
        return redirect("backoffice:index")

    try:
        form.save(
            request=request,
            use_https=request.is_secure(),
            subject_template_name="registration/password_reset_subject.txt",
            email_template_name="registration/password_reset_email.txt",
            html_email_template_name="registration/password_reset_email.html",
        )
    except (SMTPException, OSError):
        logger.exception(
            "Password reset email delivery failed for user id %s",
            collaborator.pk,
        )
        messages.error(
            request,
            "No se pudo enviar el correo de restablecimiento. Revisa la configuración del correo.",
        )
    else:
        messages.success(
            request,
            f"Se solicitó el envío de instrucciones a {collaborator.email}.",
        )
    return redirect("backoffice:index")


@superuser_required
def reset_mfa(request, pk):
    if request.method != "POST":
        raise PermissionDenied
    collaborator = get_object_or_404(User, pk=pk)
    if collaborator.pk == request.user.pk:
        messages.error(request, "Usa el flujo de recuperación de tu propia cuenta.")
        return redirect("backoffice:index")

    perfil, _ = Perfil.objects.get_or_create(user=collaborator)
    perfil.mfa_secret = ""
    perfil.save(update_fields=["mfa_secret"])

    now = timezone.now()
    for session in Session.objects.filter(expire_date__gt=now):
        if str(session.get_decoded().get("_auth_user_id")) == str(collaborator.pk):
            session.delete()

    messages.success(
        request,
        "Se restableció el MFA y se cerraron las sesiones del colaborador.",
    )
    return redirect("backoffice:index")
