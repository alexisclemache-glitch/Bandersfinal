import os
import pyotp
import qrcode
import io
from django.shortcuts import render, redirect, get_object_or_404
from django.views.generic import ListView, DetailView, UpdateView
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.urls import reverse_lazy
from django.contrib.auth import get_user_model
from django.db.models import Count
from django.http import (
    FileResponse,
    Http404,
    HttpResponse,
    HttpResponseForbidden,
    HttpResponseNotModified,
    JsonResponse,
)
from django.views.decorators.http import require_POST
from django.views.static import was_modified_since
from django.conf import settings
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils.http import http_date

# Importamos modelos y formularios locales
from .models import Perfil, DocumentoAdjunto, NotaKeep
from .forms import PerfilForm, DocumentoForm, NotaKeepForm
from proyectoBanders.file_validation import (
    optimize_uploaded_image,
    validate_document_upload,
)

User = get_user_model()


# ========================================================
# --- SISTEMA DE SEGURIDAD MFA (LÓGICA FINAL) ---
# ========================================================

@login_required
def mfa_verificar_view(request):
    """
    Punto de control de identidad:
    1. Si no tiene mfa_secret, genera uno temporal y muestra el QR.
    2. Si tiene mfa_secret, pide los 6 dígitos.
    """
    perfil, _ = Perfil.objects.get_or_create(user=request.user)

    # Si ya verificó esta sesión, directo al dashboard
    if request.session.get('mfa_authenticated'):
        return redirect('dashboard:index')

    # Obtener el secreto (de la DB o temporal de la sesión para el registro inicial)
    secret = perfil.mfa_secret if perfil.mfa_secret else request.session.get('mfa_secret_setup')

    if request.method == 'POST':
        otp_token = request.POST.get('otp_token', '').strip()

        if not secret:
            messages.error(request, "Error de sesión. Recargue la página para generar un nuevo QR.")
            return redirect('abogados:mfa_verificar')

        totp = pyotp.TOTP(secret)

        if totp.verify(otp_token):
            # MARCA DE SESIÓN: Esto es lo que lee el Middleware
            request.session['mfa_authenticated'] = True

            # Si es la primera vez (vinculación), guardamos el secreto en el modelo Perfil
            if not perfil.mfa_secret:
                perfil.mfa_secret = secret
                perfil.save()

            # Limpiar sesión temporal
            if 'mfa_secret_setup' in request.session:
                del request.session['mfa_secret_setup']

            messages.success(request, "Verificación exitosa. Bienvenido al sistema.")
            return redirect('dashboard:index')
        else:
            messages.error(request, "El código ingresado es incorrecto.")

    context = {
        'mfa_configurado': bool(perfil.mfa_secret),
    }
    return render(request, 'abogados/mfa_verificar.html', context)


@login_required
def qr_code_image(request):
    """Genera dinámicamente la imagen PNG del QR para Google Authenticator."""
    perfil, _ = Perfil.objects.get_or_create(user=request.user)

    # Si ya tiene secreto lo usamos, si no, creamos uno nuevo para esta sesión
    if perfil.mfa_secret:
        secret = perfil.mfa_secret
    else:
        secret = request.session.get('mfa_secret_setup')
        if not secret:
            secret = pyotp.random_base32()
            request.session['mfa_secret_setup'] = secret

    # Configuración del QR
    uri = pyotp.totp.TOTP(secret).provisioning_uri(
        name=request.user.email,
        issuer_name="Consorcio Banders"
    )

    img = qrcode.make(uri)
    buf = io.BytesIO()
    img.save(buf)
    buf.seek(0)
    return HttpResponse(buf.getvalue(), content_type="image/png")


def espera_aprobacion_view(request):
    """Página de destino cuando el abogado tiene cuenta pero no el 'check' del Admin."""
    return render(request, "usuarios/espera_aprobacion.html")


# ========================================================
# --- VISTAS DEL DIRECTORIO Y PERFILES ---
# ========================================================

class ColaboradoresListView(LoginRequiredMixin, ListView):
    model = Perfil
    template_name = 'abogados/colaboradores_list.html'
    context_object_name = 'colaboradores'

    def get_queryset(self):
        return (
            Perfil.objects.select_related('user')
            .filter(
                user__esta_aprobado=True,
                user__is_active=True,
            )
            .annotate(total_documentos=Count('documentos'))
            .order_by('user__first_name')
        )


class PerfilDetailView(LoginRequiredMixin, DetailView):
    model = Perfil
    template_name = 'abogados/perfil_detail.html'
    context_object_name = 'colaborador'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        perfil = self.object
        context['es_dueno'] = (self.request.user == perfil.user)
        context['documentos'] = perfil.documentos.all().order_by('-fecha_subida')
        context['notas'] = perfil.notas_keep.all().order_by('-fecha_creacion')
        context['doc_form'] = DocumentoForm()
        context['nota_form'] = NotaKeepForm()
        return context

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest'

        # Solo el dueño del perfil o el admin pueden subir archivos/notas
        if not (request.user == self.object.user or request.user.is_superuser):
            if is_ajax:
                return JsonResponse(
                    {'success': False, 'message': 'No tienes permiso para modificar este perfil.'},
                    status=403,
                )
            messages.error(request, "No tiene permiso para realizar esta acción.")
            return redirect('abogados:perfil_detail', pk=self.object.pk)

        # 1. Actualizar Multimedia (Foto, Portada, CV)
        if 'actualizar_imagen' in request.POST:
            if not any(request.FILES.get(field_name) for field_name in ('foto', 'portada', 'hoja_vida')):
                message = "Selecciona al menos un archivo para actualizar."
                if is_ajax:
                    return JsonResponse(
                        {'success': False, 'message': message},
                        status=400,
                    )
                messages.warning(request, message)
                return redirect('abogados:perfil_detail', pk=self.object.pk)
            optimized_images = {}
            image_limits = {'foto': (600, 600), 'portada': (1600, 600)}
            try:
                for field_name, max_size in image_limits.items():
                    image = request.FILES.get(field_name)
                    if image:
                        optimized_images[field_name] = optimize_uploaded_image(
                            image,
                            max_size=max_size,
                        )
                hoja_vida = request.FILES.get('hoja_vida')
                if hoja_vida:
                    validate_document_upload(hoja_vida)
            except ValidationError as exc:
                message = " ".join(exc.messages)
                if is_ajax:
                    return JsonResponse(
                        {'success': False, 'message': message},
                        status=400,
                    )
                messages.error(request, message)
                return redirect('abogados:perfil_detail', pk=self.object.pk)

            if 'foto' in optimized_images:
                self.object.foto = optimized_images['foto']
            if 'portada' in optimized_images:
                self.object.portada = optimized_images['portada']
            if 'hoja_vida' in request.FILES:
                self.object.hoja_vida = request.FILES['hoja_vida']
            self.object.save()
            if is_ajax:
                portada_url = (
                    reverse(
                        'media_protegido',
                        kwargs={'ruta_archivo': self.object.portada.name},
                    )
                    if self.object.portada_disponible
                    else f"{settings.STATIC_URL}images/portada_abogados.jpg"
                )
                hoja_vida_url = (
                    reverse(
                        'media_protegido',
                        kwargs={'ruta_archivo': self.object.hoja_vida.name},
                    )
                    if self.object.hoja_vida_disponible
                    else ''
                )
                return JsonResponse(
                    {
                        'success': True,
                        'document': {
                            'photo_url': self.object.get_foto_url,
                            'cover_url': portada_url,
                            'cv_url': hoja_vida_url,
                            'cv_available': bool(hoja_vida_url),
                        },
                    }
                )
            messages.success(request, "Multimedia actualizado correctamente.")

        # 2. Subir Archivo a la Bóveda
        elif 'subir_archivo' in request.POST:
            form = DocumentoForm(request.POST, request.FILES)
            if not form.is_valid():
                if is_ajax:
                    return JsonResponse(
                        {
                            'success': False,
                            'message': 'Revisa el nombre y el archivo seleccionado.',
                            'errors': form.errors.get_json_data(),
                        },
                        status=400,
                    )
            else:
                doc = form.save(commit=False)
                doc.perfil = self.object
                doc.save()
                if is_ajax:
                    return JsonResponse(
                        {
                            'success': True,
                            'document': {
                                'id': doc.pk,
                                'name': doc.nombre,
                                'icon': doc.extension(),
                                'uploaded_at': doc.fecha_subida.strftime('%d %b, %Y'),
                                'download_url': reverse(
                                    'media_protegido',
                                    kwargs={'ruta_archivo': doc.archivo.name},
                                ),
                                'delete_url': reverse(
                                    'abogados:documento_delete',
                                    args=[doc.pk],
                                ),
                            },
                        },
                        status=201,
                    )
                messages.success(request, "Documento añadido a la bóveda.")

        # 3. Crear Nota Rápida
        elif 'crear_nota' in request.POST:
            form = NotaKeepForm(request.POST)
            if form.is_valid():
                nota = form.save(commit=False)
                nota.perfil = self.object
                nota.save()
                messages.success(request, "Nota guardada.")

        return redirect('abogados:perfil_detail', pk=self.object.pk)


class PerfilUpdateView(LoginRequiredMixin, UpdateView):
    """Vista para editar información de texto (especialidad, bio, etc.)"""
    model = Perfil
    form_class = PerfilForm
    template_name = 'abogados/perfil_form.html'

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_superuser:
            return queryset
        return queryset.filter(user=self.request.user)

    def get_success_url(self):
        messages.success(self.request, "Perfil profesional actualizado.")
        return reverse_lazy('abogados:perfil_detail', kwargs={'pk': self.object.pk})


# ========================================================
# --- CONTROL ADMINISTRATIVO ---
# ========================================================

@login_required
def nota_keep_delete(request, pk):
    nota = get_object_or_404(NotaKeep, pk=pk)
    pk_perfil = nota.perfil.pk
    if request.user == nota.perfil.user or request.user.is_superuser:
        nota.delete()
        messages.success(request, "Nota eliminada.")
    return redirect('abogados:perfil_detail', pk=pk_perfil)


@login_required
@require_POST
def documento_adjunto_delete(request, pk):
    doc = get_object_or_404(DocumentoAdjunto, pk=pk)
    pk_perfil = doc.perfil.pk
    is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest'
    if request.user != doc.perfil.user and not request.user.is_superuser:
        if is_ajax:
            return JsonResponse(
                {'success': False, 'message': 'No tienes permiso para eliminar este archivo.'},
                status=403,
            )
        messages.error(request, "No tiene permiso para eliminar este archivo.")
        return redirect('abogados:perfil_detail', pk=pk_perfil)

    doc.delete()
    if is_ajax:
        return JsonResponse({'success': True})
    messages.success(request, "Archivo eliminado de la bóveda.")
    return redirect('abogados:perfil_detail', pk=pk_perfil)


@login_required
def media_protegido(request, ruta_archivo):
    """
    Vista de seguridad para servir archivos de MEDIA.
    Asegura que nadie externo pueda ver los PDFs o fotos mediante URL directa.
    """
    if not request.session.get('mfa_authenticated') or \
            (not request.user.is_superuser and not request.user.esta_aprobado):
        return HttpResponseForbidden("Acceso restringido a colaboradores aprobados.")

    media_root = os.path.realpath(settings.MEDIA_ROOT)
    full_path = os.path.realpath(os.path.join(media_root, ruta_archivo))
    try:
        dentro_de_media = os.path.commonpath([media_root, full_path]) == media_root
    except ValueError:
        dentro_de_media = False

    if not dentro_de_media:
        raise Http404("El documento solicitado no existe.")

    if not os.path.isfile(full_path):
        raise Http404("El documento solicitado no existe.")

    ext = os.path.splitext(full_path)[1].lower()
    es_imagen = ext in ['.jpg', '.jpeg', '.png', '.webp']

    # Si es imagen, se muestra con caché privada en el navegador; si es PDF u otro, se descarga
    content_type = None
    statobj = None
    if es_imagen:
        content_type = {
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.png': 'image/png',
            '.webp': 'image/webp',
        }[ext]
        statobj = os.stat(full_path)
        if not was_modified_since(
            request.META.get('HTTP_IF_MODIFIED_SINCE'),
            statobj.st_mtime,
        ):
            not_modified = HttpResponseNotModified()
            not_modified['Cache-Control'] = 'private, max-age=3600'
            not_modified['Last-Modified'] = http_date(statobj.st_mtime)
            return not_modified

    response = FileResponse(
        open(full_path, 'rb'),
        as_attachment=not es_imagen,
        content_type=content_type,
    )
    response['X-Content-Type-Options'] = 'nosniff'
    if statobj is not None:
        response['Last-Modified'] = http_date(statobj.st_mtime)
        response['Cache-Control'] = 'private, max-age=3600'
    return response