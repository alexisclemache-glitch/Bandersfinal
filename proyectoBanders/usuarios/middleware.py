from django.shortcuts import redirect
from django.urls import reverse, NoReverseMatch


class ProtegerMFAMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.user.is_authenticated:
            return self.get_response(request)

        if request.path.startswith('/static/') or request.path.startswith('/__debug__/'):
            return self.get_response(request)

        # 2. DEFINICIÓN DE RUTAS DE ESCAPE
        # Estas rutas SIEMPRE deben estar accesibles para que el usuario no se atrape
        try:
            rutas_permitidas = [
                reverse('abogados:mfa_verificar'),  # Pantalla de 6 dígitos / QR
                reverse('abogados:qr_code_image'),  # La imagen del QR
                reverse('abogados:espera_aprobacion'),  # Pantalla de "Esperando al Admin"
                reverse('account_logout'),  # Para poder cerrar sesión
                reverse('usuarios:logout'),
            ]
        except NoReverseMatch:
            rutas_permitidas = []

        # Si el usuario ya está en una de estas rutas, lo dejamos seguir
        if request.path in rutas_permitidas:
            return self.get_response(request)

        # 3. MFA is required for superusers and collaborators.
        perfil = getattr(request.user, 'perfil', None)
        if not perfil:
            return redirect('abogados:mfa_verificar')

        mfa_completado_en_sesion = request.session.get('mfa_authenticated', False)
        if not mfa_completado_en_sesion:
            return redirect('abogados:mfa_verificar')

        if not request.user.is_superuser and not request.user.esta_aprobado:
            return redirect('abogados:espera_aprobacion')

        return self.get_response(request)