from decimal import Decimal
from io import BytesIO

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.http import require_POST
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from xml.sax.saxutils import escape

from .forms import ExpedienteForm
from .models import DocumentoExpediente, Expediente, NotaExpediente
from proyectoBanders.backoffice.services import queue_deletion_request
from proyectoBanders.file_validation import validate_document_upload


@login_required
def lista_expedientes(request):
    abrir_modal = False
    if request.method == 'POST':
        # Manejo de Notas Rápidas
        if 'btn_nota_rapida' in request.POST:
            exp_id = request.POST.get('expediente_id')
            contenido = request.POST.get('contenido')
            if exp_id and contenido:
                NotaExpediente.objects.create(
                    expediente_id=exp_id,
                    contenido=contenido,
                    autor=request.user
                )
                messages.success(request, "✅ Nota registrada.")
            return redirect('expedientes:lista_expedientes')

        # Manejo de Nuevo Expediente
        form = ExpedienteForm(request.POST)
        if form.is_valid():
            nuevo = form.save(commit=False)
            nuevo.creado_por = request.user
            nuevo.save()
            messages.success(request, "✅ Expediente creado con éxito.")
            if request.POST.get('return_to_client') == '1':
                return redirect('clientes:detail', pk=nuevo.cliente_id)
            return redirect('expedientes:lista_expedientes')
        else:
            abrir_modal = True
    else:
        initial = {}
        cliente_id = request.GET.get('cliente')
        if cliente_id:
            initial['cliente'] = get_object_or_404(
                ExpedienteForm.base_fields['cliente'].queryset,
                pk=cliente_id,
            )
        form = ExpedienteForm(initial=initial)

    expedientes = Expediente.objects.select_related('cliente', 'creado_por').prefetch_related(
        'notas_seguimiento', 'archivos_expediente'
    ).all().order_by('-id')

    return render(request, 'expedientes/expediente_form.html', {
        'expedientes': expedientes,
        'form': form,
        'abrir_modal': abrir_modal
    })


@login_required
def detalle_expediente(request, pk):
    expediente = get_object_or_404(
        Expediente.objects.select_related('cliente', 'creado_por').prefetch_related(
            'notas_seguimiento__autor',
            'archivos_expediente',
        ),
        pk=pk,
    )
    return render(
        request,
        'expedientes/expediente_detail.html',
        {'expediente': expediente},
    )


@login_required
def editar_expediente(request, pk):
    expediente = get_object_or_404(Expediente, pk=pk)
    if request.method == "POST":
        form = ExpedienteForm(request.POST, instance=expediente)
        if form.is_valid():
            form.save()
            messages.success(request, "Los datos del expediente se actualizaron.")
            return redirect("expedientes:detail", pk=expediente.pk)
    else:
        form = ExpedienteForm(instance=expediente)

    return render(
        request,
        "expedientes/expediente_edit.html",
        {"expediente": expediente, "form": form},
    )


@login_required
def descargar_expediente(request, pk):
    expediente = get_object_or_404(
        Expediente.objects.select_related("cliente", "creado_por").prefetch_related(
            "archivos_expediente",
            "notas_seguimiento__autor",
            "pagos_registrados__abonos__usuario_creador",
        ),
        pk=pk,
    )
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title=f"Expediente {expediente.titulo}",
        author="Banders",
    )
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="BandersBrand",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9,
            textColor=colors.HexColor("#5b4ce1"),
            alignment=TA_CENTER,
            spaceAfter=5,
        )
    )
    styles.add(
        ParagraphStyle(
            name="LegalHeading",
            parent=styles["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=11,
            textColor=colors.HexColor("#263449"),
            spaceBefore=12,
            spaceAfter=6,
        )
    )
    styles.add(
        ParagraphStyle(
            name="LegalBody",
            parent=styles["BodyText"],
            fontName="Helvetica",
            fontSize=9,
            leading=13,
            textColor=colors.HexColor("#334155"),
        )
    )
    styles.add(
        ParagraphStyle(
            name="LegalLabel",
            parent=styles["BodyText"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=11,
            textColor=colors.HexColor("#64748b"),
        )
    )

    def paragraph(value, style="LegalBody"):
        printable_value = str(value or "No registrado").encode(
            "cp1252", errors="ignore"
        ).decode("cp1252")
        safe_value = (
            escape(printable_value)
            .replace("\r\n", "\n")
            .replace("\n", "<br/>")
        )
        return Paragraph(safe_value, styles[style])

    def field_row(label, value):
        return [paragraph(label, "LegalLabel"), paragraph(value)]

    cliente = expediente.cliente
    abogado = (
        expediente.creado_por.get_full_name()
        or expediente.creado_por.get_username()
        if expediente.creado_por
        else "No registrado"
    )
    rows = [
        field_row("CLIENTE", f"{cliente.nombre} {cliente.apellido}"),
        field_row("CÉDULA / RUC", cliente.rut),
        field_row("CORREO", cliente.email),
        field_row("TELÉFONO", cliente.telefono),
        field_row("DIRECCIÓN", cliente.direccion),
        field_row(
            "PROVINCIA / CANTÓN",
            " / ".join(filter(None, [cliente.provincia, cliente.canton])),
        ),
        field_row("ESTADO CIVIL", cliente.get_estado_civil_display()),
        field_row("ESTADO DEL CLIENTE", cliente.get_estado_operativo_display()),
        field_row("CLIENTE ACTIVO", "Sí" if cliente.esta_activo else "No"),
        field_row(
            "FECHA DE REGISTRO DEL CLIENTE",
            timezone.localtime(cliente.fecha_registro).strftime("%d/%m/%Y %H:%M"),
        ),
        field_row("EXPEDIENTE", expediente.titulo),
        field_row("NÚMERO DE PROCESO", expediente.numero_proceso),
        field_row("MATERIA", expediente.get_tipo_expediente_display()),
        field_row("ESTADO", expediente.get_estado_display()),
        field_row("PRIORIDAD", expediente.get_prioridad_display()),
        field_row("ABOGADO QUE ABRIÓ", abogado),
        field_row("FECHA DE APERTURA", expediente.fecha_inicio.strftime("%d/%m/%Y")),
        field_row(
            "ÚLTIMA ACTUALIZACIÓN",
            timezone.localtime(expediente.actualizado_en).strftime("%d/%m/%Y %H:%M"),
        ),
        field_row("HONORARIOS REGISTRADOS", f"${expediente.honorarios_totales:,.2f}"),
    ]
    story = [
        paragraph("BANDERS · SERVICIOS JURÍDICOS", "BandersBrand"),
        Paragraph("INFORME JURÍDICO DEL EXPEDIENTE", styles["Title"]),
        paragraph(
            "Documento informativo generado a partir de los datos registrados en el sistema. "
            "No agrega hechos ni conclusiones que no consten en el expediente."
        ),
        Spacer(1, 5 * mm),
        HRFlowable(width="100%", thickness=1, color=colors.HexColor("#dbe3ee")),
        Paragraph("I. IDENTIFICACIÓN DEL CLIENTE Y DEL CASO", styles["LegalHeading"]),
    ]
    case_table = Table(rows, colWidths=[48 * mm, 122 * mm], hAlign="LEFT")
    case_table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#e8edf4")),
            ]
        )
    )
    story.append(case_table)

    story.append(Paragraph("II. DESCRIPCIÓN Y ANTECEDENTES", styles["LegalHeading"]))
    story.append(paragraph(expediente.descripcion))

    story.append(Paragraph("III. DOCUMENTOS REGISTRADOS", styles["LegalHeading"]))
    documents = list(expediente.archivos_expediente.all())
    if documents:
        for item in documents:
            story.append(
                paragraph(
                    f"{item.nombre} · cargado el {item.fecha_subida.strftime('%d/%m/%Y')}"
                )
            )
    else:
        story.append(paragraph("No hay documentos adjuntos registrados."))

    story.append(Paragraph("IV. ACTUACIONES Y SEGUIMIENTO", styles["LegalHeading"]))
    notes = list(expediente.notas_seguimiento.all())
    if notes:
        for note in notes:
            author = (
                note.autor.get_full_name() or note.autor.get_username()
                if note.autor
                else "Usuario eliminado"
            )
            story.append(
                KeepTogether(
                    [
                        paragraph(note.contenido),
                        paragraph(
                            f"{note.fecha_creacion.strftime('%d/%m/%Y %H:%M')} · {author}",
                            "LegalLabel",
                        ),
                        Spacer(1, 2 * mm),
                    ]
                )
            )
    else:
        story.append(paragraph("No hay actuaciones registradas."))

    story.append(Paragraph("V. OBLIGACIONES Y ABONOS ASOCIADOS", styles["LegalHeading"]))
    payments = list(expediente.pagos_registrados.all())
    if payments:
        for payment in payments:
            payment_abonos = list(payment.abonos.all())
            total_abonado = sum(
                (abono.monto for abono in payment_abonos),
                Decimal("0.00"),
            )
            saldo = max(payment.total_deuda - total_abonado, Decimal("0.00"))
            story.append(
                paragraph(
                    f"Transacción {payment.transaccion_id} · "
                    f"{payment.get_concepto_display()} · "
                    f"fecha {payment.fecha_creacion.strftime('%d/%m/%Y %H:%M')} · "
                    f"total ${payment.total_deuda:,.2f} · "
                    f"saldo ${saldo:,.2f} · "
                    f"{payment.get_estado_display()} · "
                    f"notas: {payment.notas_pago or 'Sin notas'}"
                )
            )
            for abono in payment_abonos:
                responsible = (
                    abono.usuario_creador.get_full_name()
                    or abono.usuario_creador.get_username()
                    if abono.usuario_creador
                    else "No registrado"
                )
                reference = abono.referencia_bancaria or "Sin referencia"
                receipt = (
                    abono.comprobante_file.name.rsplit("/", 1)[-1]
                    if abono.comprobante_file
                    else "Sin comprobante"
                )
                story.append(
                    paragraph(
                        f"Abono ${abono.monto:,.2f} · "
                        f"{abono.fecha_abono.strftime('%d/%m/%Y %H:%M')} · "
                        f"{abono.get_metodo_pago_display()} · "
                        f"referencia: {reference} · comprobante: {receipt} · "
                        f"{responsible}"
                    )
                )
    else:
        story.append(paragraph("No hay obligaciones ni abonos asociados."))

    generated_at = timezone.localtime().strftime("%d/%m/%Y %H:%M")

    def draw_footer(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor("#dbe3ee"))
        canvas.line(20 * mm, 15 * mm, A4[0] - 20 * mm, 15 * mm)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#64748b"))
        canvas.drawString(20 * mm, 10 * mm, f"Generado por Banders · {generated_at}")
        canvas.drawRightString(A4[0] - 20 * mm, 10 * mm, f"Página {doc.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)
    response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
    filename = slugify(expediente.titulo) or "caso"
    response["Content-Disposition"] = (
        f'attachment; filename="expediente-{expediente.pk}-{filename}.pdf"'
    )
    return response


@login_required
def actualizar_estado_expediente(request, pk):
    """
    Cambia el estado de ABIERTO a CERRADO y viceversa.
    Optimizado para responder a la petición AJAX del Calendario.
    """
    expediente = get_object_or_404(Expediente, pk=pk)

    # Normalizamos el string para evitar errores de mayúsculas/minúsculas
    estado_actual = expediente.estado.upper() if expediente.estado else "ABIERTO"

    if estado_actual == 'ABIERTO':
        expediente.estado = 'CERRADO'
        color = 'bg-danger'
        label = 'CERRADO'
    else:
        expediente.estado = 'ABIERTO'
        color = 'bg-success'
        label = 'ABIERTO'

    expediente.save()

    # Respuesta para el AJAX del calendario o botones dinámicos
    if request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.GET.get('ajax'):
        return JsonResponse({
            'status': 'ok',
            'nuevo_estado': label,
            'nuevo_color': color
        })

    # Respuesta para clicks normales en la lista de expedientes
    messages.info(request, f"El expediente {expediente.titulo} ahora está {label}.")
    return redirect('expedientes:lista_expedientes')


@login_required
@require_POST
def eliminar_expediente(request, pk):
    expediente = get_object_or_404(Expediente, pk=pk)
    deletion_request, created = queue_deletion_request(expediente, request.user)
    if created:
        messages.info(
            request,
            "La solicitud se envió al Back Office; el expediente no se borrará hasta su aprobación.",
        )
    else:
        messages.info(request, "Ya existe una solicitud pendiente para este expediente.")
    return redirect("expedientes:detail", pk=expediente.pk)


@login_required
@require_POST
def upload_expediente_document(request, expediente_id):
    expediente = get_object_or_404(Expediente, pk=expediente_id)
    archivo = request.FILES.get('archivo')
    nombre = request.POST.get('nombre', '').strip()
    is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest'

    if not archivo or not nombre:
        message = "Indica el nombre y selecciona un archivo."
        if is_ajax:
            return JsonResponse({'success': False, 'message': message}, status=400)
        messages.error(request, message)
        return redirect('expedientes:lista_expedientes')

    try:
        validate_document_upload(archivo)
    except ValidationError as exc:
        message = " ".join(exc.messages)
        if is_ajax:
            return JsonResponse({'success': False, 'message': message}, status=400)
        messages.error(request, message)
        return redirect('expedientes:lista_expedientes')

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
                },
            },
            status=201,
        )

    messages.success(request, f"Documento '{document.nombre}' adjuntado.")
    return redirect('expedientes:lista_expedientes')