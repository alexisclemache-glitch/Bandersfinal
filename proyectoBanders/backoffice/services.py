from proyectoBanders.expedientes.models import Expediente
from proyectoBanders.pagos.models import Abono, Pago

from .models import DeletionRequest


def queue_deletion_request(target, requester):
    if isinstance(target, Expediente):
        target_type = "expediente"
        expediente = target
        amount = None
        record_date = target.fecha_inicio
        record_responsible = target.creado_por
    elif isinstance(target, Abono):
        target_type = "abono"
        expediente = target.pago_asociado.expediente
        amount = target.monto
        record_date = target.fecha_abono
        record_responsible = target.usuario_creador
    elif isinstance(target, Pago):
        target_type = "pago"
        expediente = target.expediente
        amount = target.total_deuda
        record_date = target.fecha_creacion
        record_responsible = None
    else:
        raise TypeError("Solo se pueden solicitar expedientes, abonos o transacciones.")

    if hasattr(record_date, "date"):
        record_date = record_date.date()

    responsible_name = ""
    if record_responsible:
        responsible_name = (
            record_responsible.get_full_name()
            or record_responsible.get_username()
        )

    return DeletionRequest.objects.get_or_create(
        target_type=target_type,
        target_id=target.pk,
        status="pending",
        defaults={
            "client_name": (
                f"{expediente.cliente.nombre} {expediente.cliente.apellido}".strip()
            ),
            "client_identifier": expediente.cliente.rut,
            "case_title": expediente.titulo,
            "case_reference": expediente.numero_proceso or "",
            "record_date": record_date,
            "amount": amount,
            "record_responsible": responsible_name,
            "requester": requester,
        },
    )
