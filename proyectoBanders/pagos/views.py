from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse
from django.contrib import messages
from .models import Pago, Abono, CONCEPTO_CHOICES, METODOS_PAGO_CHOICES
from proyectoBanders.expedientes.models import Expediente
from django.core.paginator import Paginator
from django.db.models import Case, DecimalField, F, Q, Sum, Value, When
from django.db.models.functions import Coalesce
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.contrib.auth.decorators import login_required
from django.urls import reverse
from django.views.decorators.http import require_POST
from proyectoBanders.backoffice.services import queue_deletion_request
import uuid, urllib.parse

# --- LISTADO DE PAGOS ---
@login_required
def lista_pagos(request):
    query = request.GET.get('q', '').strip()
    monto_field = DecimalField(max_digits=12, decimal_places=2)
    pagos = Pago.objects.select_related('expediente__cliente').only(
        'id',
        'transaccion_id',
        'total_deuda',
        'expediente__id',
        'expediente__titulo',
        'expediente__cliente__id',
        'expediente__cliente__nombre',
        'expediente__cliente__apellido',
        'expediente__cliente__rut',
    ).annotate(
        total_abonado_calculado=Coalesce(
            Sum('abonos__monto'),
            Value(Decimal('0.00')),
            output_field=monto_field,
        )
    ).annotate(
        saldo_actual=Case(
            When(
                total_deuda__gt=F('total_abonado_calculado'),
                then=F('total_deuda') - F('total_abonado_calculado'),
            ),
            default=Value(Decimal('0.00')),
            output_field=monto_field,
        )
    ).order_by('-id')
    expedientes = Expediente.objects.select_related('cliente').only(
        'id', 'titulo', 'cliente__id', 'cliente__nombre', 'cliente__apellido'
    )

    if query:
        query_upper = query.upper()
        reference_prefix = (
            query_upper[4:] if query_upper.startswith('TXN-') else query_upper
        )
        search = (
            Q(transaccion_id__startswith=query_upper)
            | Q(transaccion_id__startswith=f'TXN-{reference_prefix}')
            | Q(expediente__cliente__rut__startswith=query)
            | Q(expediente__cliente__nombre__startswith=query_upper)
            | Q(expediente__cliente__apellido__startswith=query_upper)
        )
        if query.isdecimal() and len(query) <= 19 and int(query) <= 9223372036854775807:
            search |= Q(pk=int(query))

        name_parts = query_upper.split()
        if len(name_parts) > 1:
            for split_at in range(1, len(name_parts)):
                given_names = ' '.join(name_parts[:split_at])
                surnames = ' '.join(name_parts[split_at:])
                search |= Q(
                    expediente__cliente__nombre__startswith=given_names,
                    expediente__cliente__apellido__startswith=surnames,
                )
                search |= Q(
                    expediente__cliente__apellido__startswith=given_names,
                    expediente__cliente__nombre__startswith=surnames,
                )
        pagos = pagos.filter(search)

    page_obj = Paginator(pagos, 25).get_page(request.GET.get('page'))

    return render(request, 'pagos/transactions.html', {
        'pagos': page_obj.object_list,
        'page_obj': page_obj,
        'expedientes': expedientes,
        'busqueda': query,
        'conceptos': CONCEPTO_CHOICES,
        'metodos': METODOS_PAGO_CHOICES
    })

# --- CREAR NUEVA OBLIGACIÓN ---
@login_required
@require_POST
def crear_nuevo_pago(request):
    if request.method == 'POST':
        try:
            exp_id = request.POST.get('expediente')
            monto = request.POST.get('monto_total')
            if not monto or Decimal(monto) <= 0:
                messages.warning(request, "El monto total debe ser mayor a 0.")
                return redirect('pagos:lista_pagos')

            Pago.objects.create(
                expediente_id=exp_id,
                total_deuda=Decimal(monto),
                transaccion_id=f"TXN-{uuid.uuid4().hex[:8].upper()}"
            )
            messages.success(request, "Transacción creada con éxito.")
        except Exception as e:
            messages.error(request, f"Error al crear transacción: {e}")
    return redirect('pagos:lista_pagos')

# --- REGISTRAR ABONO ---
@login_required
@require_POST
def registrar_abono(request, pago_id):
    pago = get_object_or_404(Pago, id=pago_id)

    if request.method == 'POST':
        try:
            monto_abono = request.POST.get('monto')
            # Aseguramos minúsculas para coincidir con METODOS_PAGO_CHOICES
            metodo = request.POST.get('metodo_pago', 'efectivo').lower()

            if monto_abono and Decimal(monto_abono) > 0:
                # Creamos el abono vinculando al usuario actual
                Abono.objects.create(
                    pago_asociado=pago,
                    monto=Decimal(monto_abono),
                    metodo_pago=metodo,
                    usuario_creador=request.user
                )
                messages.success(request, f"¡Éxito! Abono de ${monto_abono} registrado correctamente.")
            else:
                messages.warning(request, "Debe ingresar un monto válido.")

        except ValidationError as e:
            # Captura el raise ValidationError del model.clean()
            messages.error(request, f"{e.message if hasattr(e, 'message') else e.messages[0]}")
        except Exception as e:
            messages.error(request, f"Error inesperado: {e}")

    return redirect('pagos:lista_pagos')

# --- DETALLE JSON PARA MODALES ---
@login_required
def detalle_pago_json(request, pago_id):
    pago = get_object_or_404(Pago, id=pago_id)
    cliente = pago.expediente.cliente

    abonos = [{
        'id': a.id,
        'monto': float(a.monto),
        'fecha': a.fecha_abono.strftime('%d/%m/%Y'),
        'metodo': a.get_metodo_pago_display(),
        'usuario': a.usuario_creador.get_full_name() or a.usuario_creador.username if a.usuario_creador else "Sistema"
    } for a in pago.abonos.all().order_by('-fecha_abono')]

    msg = f"Estimado {cliente.nombre}, su saldo pendiente en Banders es ${pago.saldo_pendiente:,.2f}"

    return JsonResponse({
        'id': pago.id,
        'nombre': f"{cliente.nombre} {cliente.apellido}",
        'rut': cliente.rut,
        'foto_url': cliente.get_foto_url,
        'foto_disponible': cliente.foto_disponible,
        'perfil_url': reverse('clientes:detail', args=[cliente.pk]),
        'total_contrato': float(pago.total_deuda),
        'telefono': cliente.telefono,
        'saldo': float(pago.saldo_pendiente),
        'txn': pago.transaccion_id,
        'abonos': abonos,
        'ws_link': f"https://api.whatsapp.com/send?phone={cliente.telefono}&text={urllib.parse.quote(msg)}"
    })

# --- ELIMINACIÓN ---
@login_required
@require_POST
def eliminar_abono(request, abono_id):
    abono = get_object_or_404(
        Abono.objects.select_related(
            'pago_asociado__expediente__cliente',
            'usuario_creador',
        ),
        id=abono_id,
    )
    _, created = queue_deletion_request(abono, request.user)
    if created:
        messages.info(
            request,
            "La solicitud para eliminar el abono se envió al Back Office; no se borrará hasta su aprobación.",
        )
    else:
        messages.info(request, "Ya existe una solicitud pendiente para este abono.")
    return redirect('pagos:lista_pagos')

@login_required
@require_POST
def eliminar_transaccion(request, pago_id):
    pago = get_object_or_404(
        Pago.objects.select_related('expediente__cliente'),
        id=pago_id,
    )
    _, created = queue_deletion_request(pago, request.user)
    if created:
        messages.info(
            request,
            "La solicitud para eliminar la transacción completa se envió al Back Office; no se borrará hasta su aprobación.",
        )
    else:
        messages.info(request, "Ya existe una solicitud pendiente para esta transacción.")
    return redirect('pagos:lista_pagos')

@login_required
def exportar_pago_pdf(request, pago_id):
    pago = get_object_or_404(Pago, id=pago_id)
    return render(request, 'pagos/pages-invoice.html', {'pago': pago})