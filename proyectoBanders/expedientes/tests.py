from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from proyectoBanders.backoffice.models import DeletionRequest
from proyectoBanders.clientes.models import Cliente

from .models import Expediente


class ExpedienteActionsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username="expediente-actions",
            email="expediente-actions@example.com",
            password="test-password",
            first_name="Abogada",
            last_name="Prueba",
            rol="abogado",
            esta_aprobado=True,
        )
        cls.cliente = Cliente.objects.create(
            nombre="ANA",
            apellido="PEREZ",
            rut="0605675899",
            email="ana@example.com",
        )
        cls.expediente = Expediente.objects.create(
            cliente=cls.cliente,
            titulo="CASO DE PRUEBA",
            numero_proceso="123-2026",
            descripcion="Resumen inicial del caso.",
            creado_por=cls.user,
        )

    def setUp(self):
        self.client.force_login(self.user)
        session = self.client.session
        session["mfa_authenticated"] = True
        session.save()

    def test_pdf_download_is_generated_as_an_attachment(self):
        response = self.client.get(
            reverse("expedientes:descargar_expediente", args=[self.expediente.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("attachment;", response["Content-Disposition"])
        self.assertTrue(response.content.startswith(b"%PDF"))

    def test_expediente_can_be_updated_from_its_edit_view(self):
        response = self.client.post(
            reverse("expedientes:editar_expediente", args=[self.expediente.pk]),
            {
                "cliente": self.cliente.pk,
                "titulo": "CASO ACTUALIZADO",
                "numero_proceso": "456-2026",
                "tipo_expediente": "civil",
                "estado": "en_proceso",
                "prioridad": "alta",
                "descripcion": "Resumen actualizado.",
            },
        )

        self.assertRedirects(
            response,
            reverse("expedientes:detail", args=[self.expediente.pk]),
        )
        self.expediente.refresh_from_db()
        self.assertEqual(self.expediente.titulo, "CASO ACTUALIZADO")
        self.assertEqual(self.expediente.descripcion, "Resumen actualizado.")

    def test_deletion_request_keeps_expediente_until_superuser_review(self):
        response = self.client.post(
            reverse("expedientes:eliminar_expediente", args=[self.expediente.pk])
        )

        self.assertRedirects(
            response,
            reverse("expedientes:detail", args=[self.expediente.pk]),
        )
        self.assertTrue(Expediente.objects.filter(pk=self.expediente.pk).exists())
        deletion_request = DeletionRequest.objects.get(
            target_type="expediente",
            target_id=self.expediente.pk,
            status="pending",
        )
        self.assertEqual(deletion_request.requester, self.user)
