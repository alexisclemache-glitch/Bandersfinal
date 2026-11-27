from django.conf import settings
from django.db import models


class DeletionRequest(models.Model):
    TARGET_TYPES = [
        ("expediente", "Expediente"),
        ("abono", "Abono"),
        ("pago", "Transacción completa"),
    ]
    STATUSES = [
        ("pending", "Pendiente"),
        ("approved", "Aprobada"),
        ("rejected", "Rechazada"),
        ("stale", "Sin efecto"),
    ]

    target_type = models.CharField(max_length=20, choices=TARGET_TYPES)
    target_id = models.PositiveBigIntegerField()
    status = models.CharField(max_length=10, choices=STATUSES, default="pending")
    client_name = models.CharField(max_length=255)
    client_identifier = models.CharField(max_length=100, blank=True)
    case_title = models.CharField(max_length=255)
    case_reference = models.CharField(max_length=100, blank=True)
    record_date = models.DateField(null=True, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    record_responsible = models.CharField(max_length=255, blank=True)
    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="deletion_requests",
    )
    requested_at = models.DateTimeField(auto_now_add=True)
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_deletion_requests",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    resolution_note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-requested_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["target_type", "target_id"],
                condition=models.Q(status="pending"),
                name="unique_pending_deletion_target",
            ),
        ]

    def __str__(self):
        return f"{self.get_target_type_display()} #{self.target_id} ({self.get_status_display()})"
