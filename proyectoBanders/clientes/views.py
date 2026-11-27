from django.views.generic import ListView, CreateView, DetailView, UpdateView, DeleteView
from django.urls import reverse, reverse_lazy
from django.shortcuts import redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.views.decorators.http import require_POST

# Importación de modelos
from .models import Cliente, DocumentoCliente
from .forms import ClienteForm  # <--- IMPORTANTE: Importamos el formulario corregido
from proyectoBanders.expedientes.models import Expediente, NotaExpediente, DocumentoExpediente
from proyectoBanders.file_validation import validate_document_upload

# --- VISTAS DE CLIENTE ---

class ClienteListView(LoginRequiredMixin, ListView):
    model = Cliente
    template_name = 'clientes/lista.html'
    context_object_name = 'clientes'

    def get_queryset(self):
        return Cliente.objects.all().order_by('-fecha_registro')

class ClienteCreateView(LoginRequiredMixin, CreateView):
    model = Cliente
    form_class = ClienteForm  # <--- CAMBIO CLAVE: Usamos form_class en lugar de fields
    template_name = 'clientes/cliente_form.html'
    success_url = reverse_lazy('clientes:list')

    def form_valid(self, form):
        # Al usar form_class, Django ya incluye request.FILES automáticamente
        form.instance.creado_por = self.request.user
        messages.success(self.request, "✅ Cliente registrado con éxito.")
        return super().form_valid(form)

class ClienteDetailView(LoginRequiredMixin, DetailView):
    model = Cliente
    template_name = 'clientes/cliente_detail.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Traemos expedientes con sus notas y archivos para optimizar carga
        context['expedientes'] = self.object.expedientes_juridicos.select_related(
            'creado_por'
        ).prefetch_related(
            'notas_seguimiento', 'archivos_expediente'
        ).order_by('-fecha_inicio')
        return context

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        # Gestión de Notas Rápidas desde el perfil
        if 'btn_nota_expediente' in request.POST:
            expediente_id = request.POST.get('expediente_id')
            contenido = request.POST.get('contenido')
            expediente = get_object_or_404(Expediente, id=expediente_id, cliente=self.object)
            if contenido:
                NotaExpediente.objects.create(expediente=expediente, contenido=contenido, autor=request.user)
                messages.success(request, "✅ Seguimiento guardado.")
        return redirect('clientes:detail', pk=self.object.pk)

class ClienteUpdateView(LoginRequiredMixin, UpdateView):
    model = Cliente
    form_class = ClienteForm  # <--- CAMBIO CLAVE: Usamos form_class en lugar de fields
    template_name = 'clientes/cliente_form.html'

    def get_success_url(self):
        messages.success(self.request, "✅ Datos del cliente actualizados.")
        return reverse_lazy('clientes:detail', kwargs={'pk': self.object.pk})

class ClienteDeleteView(LoginRequiredMixin, DeleteView):
    model = Cliente
    success_url = reverse_lazy('clientes:list')

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        if self.object.expedientes_juridicos.exists():
            messages.error(
                request,
                "No se puede eliminar este cliente mientras tenga expedientes. "
                "Solicita la eliminación de cada expediente en su ficha y espera la aprobación del Back Office.",
            )
            return redirect('clientes:detail', pk=self.object.pk)
        return super().post(request, *args, **kwargs)

# --- VISTAS DE EXPEDIENTES ---

class ExpedienteCreateView(LoginRequiredMixin, CreateView):
    model = Expediente
    # Aquí puede mantener fields o crear un ExpedienteForm similar al de Cliente
    fields = ['titulo', 'numero_proceso', 'tipo_expediente', 'estado', 'provincia_judicial', 'juzgado_unidad', 'descripcion']
    template_name = 'expedientes/expediente_form.html'

    def form_valid(self, form):
        cliente_id = self.request.GET.get('cliente')
        if cliente_id:
            form.instance.cliente = get_object_or_404(Cliente, id=cliente_id)
        form.instance.creado_por = self.request.user
        return super().form_valid(form)

    def get_success_url(self):
        return reverse_lazy('clientes:detail', kwargs={'pk': self.object.cliente.pk})

# --- GESTIÓN DE DOCUMENTOS Y ESTADOS ---

@login_required
@require_POST
def upload_document(request, pk):
    """Sube archivos a la bóveda personal del cliente (DocumentoCliente)"""
    cliente = get_object_or_404(Cliente, pk=pk)
    archivo = request.FILES.get('archivo')
    titulo_form = request.POST.get('titulo', '').strip()
    categoria_form = request.POST.get('categoria', 'otros')
    descripcion_form = request.POST.get('descripcion', '')
    is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest'

    if not archivo or not titulo_form:
        message = 'El título y el archivo son obligatorios.'
        if is_ajax:
            return JsonResponse({'success': False, 'message': message}, status=400)
        messages.warning(request, message)
        return redirect('clientes:detail', pk=pk)

    try:
        validate_document_upload(archivo)
    except ValidationError as exc:
        message = " ".join(exc.messages)
        if is_ajax:
            return JsonResponse({'success': False, 'message': message}, status=400)
        messages.error(request, message)
        return redirect('clientes:detail', pk=pk)

    document = DocumentoCliente.objects.create(
        cliente=cliente,
        archivo=archivo,
        titulo=titulo_form,
        categoria=categoria_form,
        descripcion=descripcion_form,
    )
    if is_ajax:
        return JsonResponse(
            {
                'success': True,
                'document': {
                    'id': document.pk,
                    'name': document.titulo,
                    'category': document.get_categoria_display(),
                    'download_url': reverse(
                        'media_protegido',
                        kwargs={'ruta_archivo': document.archivo.name},
                    ),
                    'delete_url': reverse(
                        'clientes:delete_document',
                        args=[document.pk],
                    ),
                },
            },
            status=201,
        )

    messages.success(request, f"Documento '{titulo_form}' subido correctamente.")
    return redirect('clientes:detail', pk=pk)

@login_required
@require_POST
def upload_expediente_document(request, expediente_id):
    """Sube archivos a un expediente específico (DocumentoExpediente)"""
    expediente = get_object_or_404(Expediente, pk=expediente_id)
    archivo = request.FILES.get('archivo')
    nombre = request.POST.get('nombre', '').strip()
    is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest'

    if not archivo or not nombre:
        message = 'El nombre y el archivo son obligatorios.'
        if is_ajax:
            return JsonResponse({'success': False, 'message': message}, status=400)
        messages.error(request, message)
        return redirect('clientes:detail', pk=expediente.cliente_id)

    try:
        validate_document_upload(archivo)
    except ValidationError as exc:
        message = " ".join(exc.messages)
        if is_ajax:
            return JsonResponse({'success': False, 'message': message}, status=400)
        messages.error(request, message)
        return redirect('clientes:detail', pk=expediente.cliente_id)

    document = DocumentoExpediente.objects.create(
        expediente=expediente,
        archivo=archivo,
        nombre=nombre,
    )
    if is_ajax:
        return JsonResponse(
            {
                'success': True,
                'document': {
                    'id': document.pk,
                    'name': document.nombre,
                    'uploaded_at': document.fecha_subida.strftime('%d %b, %Y'),
                    'download_url': reverse(
                        'media_protegido',
                        kwargs={'ruta_archivo': document.archivo.name},
                    ),
                    'delete_url': reverse(
                        'clientes:delete_escrito',
                        args=[document.pk],
                    ),
                },
            },
            status=201,
        )

    messages.success(request, f"Documento '{document.nombre}' adjuntado.")
    return redirect('clientes:detail', pk=expediente.cliente.pk)

@login_required
@require_POST
def delete_document(request, pk):
    """Elimina documento de la bóveda"""
    doc = get_object_or_404(DocumentoCliente, pk=pk)
    cliente_id = doc.cliente.id
    doc.delete()
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return JsonResponse({'success': True})
    messages.info(request, "Documento eliminado.")
    return redirect('clientes:detail', pk=cliente_id)

@login_required
@require_POST
def delete_escrito(request, pk):
    """Elimina archivo adjunto de un expediente"""
    doc = get_object_or_404(DocumentoExpediente, pk=pk)
    cliente_id = doc.expediente.cliente.id
    doc.delete()
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return JsonResponse({'success': True})
    messages.info(request, "Archivo de expediente eliminado.")
    return redirect('clientes:detail', pk=cliente_id)

@login_required
def toggle_cliente_status(request, pk):
    """Cambia el estado de activo/inactivo"""
    cliente = get_object_or_404(Cliente, pk=pk)
    cliente.esta_activo = not cliente.esta_activo
    cliente.save()

    estado = "Activado" if cliente.esta_activo else "Desactivado"
    messages.info(request, f"Cliente {cliente.nombre} ha sido {estado}.")

    return redirect('clientes:list')