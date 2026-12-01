import logging
from smtplib import SMTPException

from django.urls import reverse
from allauth.account.adapter import DefaultAccountAdapter
from allauth.core import context as allauth_context
from django.contrib import messages

logger = logging.getLogger(__name__)


class AprobacionAdminAdapter(DefaultAccountAdapter):

    def send_mail(self, template_prefix: str, email: str, context: dict) -> None:
        """Envía correos con tolerancia a fallos SMTP para evitar caídas 500/504."""
        try:
            super().send_mail(template_prefix, email, context)
        except (SMTPException, OSError):
            logger.exception(
                "No se pudo enviar el correo (%s) a %s",
                template_prefix,
                email,
            )
            request = getattr(self, 'request', None) or allauth_context.request
            if request is not None:
                messages.warning(
                    request,
                    "No se pudo enviar el correo de verificación en este momento. "
                    "Verifica la configuración SMTP o contacta al administrador.",
                )

    def get_login_redirect_url(self, request):
        """
        Determina a dónde va el usuario tras loguearse y pasar el MFA.
        """
        user = request.user

        # 1. ACCESO TOTAL: Superusuario (Dr. Cristian)
        if user.is_superuser:
            return reverse('dashboard:index')

        # 2. VERIFICACIÓN DE APROBACIÓN:
        # NO usamos logout(request) aquí para que el usuario pueda ver
        # la página de "Espera de aprobación" estando logueado.
        if not getattr(user, 'esta_aprobado', False):
            # Redirigimos a la vista que definimos en la app 'abogados'
            return reverse('abogados:espera_aprobacion')

        # 3. COLABORADORES APROBADOS
        return reverse('dashboard:index')

    def is_open_for_signup(self, request):
        """
        Permite o bloquea registros nuevos.
        """
        return True