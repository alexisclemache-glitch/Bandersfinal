import re
from decimal import Decimal
from types import SimpleNamespace
from urllib.parse import urlsplit

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from proyectoBanders.clientes.models import Cliente
from proyectoBanders.expedientes.models import Expediente
from proyectoBanders.pagos.models import Abono, Pago

from .forms import CollaboratorAdminForm
from .models import DeletionRequest
from .services import queue_deletion_request
from .views import index, review_deletion_request


class BackOfficeAccessTests(SimpleTestCase):
    def test_non_superuser_cannot_open_backoffice(self):
        request = RequestFactory().get("/backoffice/")
        request.user = SimpleNamespace(
            is_authenticated=True,
            is_superuser=False,
        )

        with self.assertRaises(PermissionDenied):
            index(request)


class DeletionApprovalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.requester = user_model.objects.create_user(
            username="deletion-requester",
            email="deletion-requester@example.com",
            password="test-password",
            first_name="Case",
            last_name="Worker",
            rol="abogado",
            esta_aprobado=True,
        )
        cls.superuser = user_model.objects.create_superuser(
            username="deletion-superuser",
            email="deletion-superuser@example.com",
            password="test-password",
            first_name="Back",
            last_name="Office",
            rol="administrador",
        )
        cls.client_record = Cliente.objects.create(
            nombre="ANA",
            apellido="PEREZ",
            rut="0605675888",
        )
        cls.expediente = Expediente.objects.create(
            cliente=cls.client_record,
            titulo="CASO PARA ELIMINACION",
            numero_proceso="ABC-2026",
            creado_por=cls.requester,
        )
        cls.pago = Pago.objects.create(
            expediente=cls.expediente,
            total_deuda=Decimal("100.00"),
            transaccion_id="TXN-DELETE01",
        )
        cls.abono = Abono.objects.create(
            pago_asociado=cls.pago,
            monto=Decimal("25.00"),
            usuario_creador=cls.requester,
        )

    def login_with_mfa(self, user):
        self.client.force_login(user)
        session = self.client.session
        session["mfa_authenticated"] = True
        session.save()

    def test_backoffice_cannot_assign_administrator_role_to_collaborator(self):
        form = CollaboratorAdminForm(instance=self.requester)
        self.assertNotIn(
            "administrador",
            [value for value, _label in form.fields["rol"].choices],
        )

        admin_form = CollaboratorAdminForm(instance=self.superuser)
        self.assertTrue(admin_form.fields["rol"].disabled)

    def test_only_superuser_can_approve_a_deletion(self):
        deletion_request, _ = queue_deletion_request(self.expediente, self.requester)
        request = RequestFactory().post("/")
        request.user = self.requester

        with self.assertRaises(PermissionDenied):
            review_deletion_request(
                request,
                pk=deletion_request.pk,
                decision="approve",
            )

    def test_superuser_approval_deletes_expediente_and_keeps_audit_record(self):
        deletion_request, _ = queue_deletion_request(self.expediente, self.requester)
        self.login_with_mfa(self.superuser)

        response = self.client.post(
            reverse(
                "backoffice:review_deletion_request",
                args=[deletion_request.pk, "approve"],
            )
        )

        self.assertRedirects(response, reverse("backoffice:index"))
        self.assertFalse(Expediente.objects.filter(pk=self.expediente.pk).exists())
        deletion_request.refresh_from_db()
        self.assertEqual(deletion_request.status, "approved")
        self.assertEqual(deletion_request.reviewer, self.superuser)
        self.assertIsNotNone(deletion_request.reviewed_at)

    def test_abono_remains_until_superuser_approves_its_request(self):
        self.login_with_mfa(self.requester)

        response = self.client.post(
            reverse("pagos:eliminar_abono", args=[self.abono.pk])
        )

        self.assertRedirects(response, reverse("pagos:lista_pagos"))
        self.assertTrue(Abono.objects.filter(pk=self.abono.pk).exists())
        deletion_request = DeletionRequest.objects.get(
            target_type="abono",
            target_id=self.abono.pk,
            status="pending",
        )

        self.login_with_mfa(self.superuser)
        self.client.post(
            reverse(
                "backoffice:review_deletion_request",
                args=[deletion_request.pk, "approve"],
            )
        )

        self.assertFalse(Abono.objects.filter(pk=self.abono.pk).exists())
        deletion_request.refresh_from_db()
        self.assertEqual(deletion_request.status, "approved")

    def test_full_transaction_deletion_is_also_queued_for_approval(self):
        self.login_with_mfa(self.requester)

        response = self.client.post(
            reverse("pagos:eliminar_transaccion", args=[self.pago.pk])
        )

        self.assertRedirects(response, reverse("pagos:lista_pagos"))
        self.assertTrue(Pago.objects.filter(pk=self.pago.pk).exists())
        deletion_request = DeletionRequest.objects.get(
            target_type="pago",
            target_id=self.pago.pk,
            status="pending",
        )
        self.assertEqual(deletion_request.amount, self.pago.total_deuda)

    def test_backoffice_displays_abono_amount_case_and_requester(self):
        queue_deletion_request(self.abono, self.requester)
        self.login_with_mfa(self.superuser)

        response = self.client.get(reverse("backoffice:index"))

        self.assertContains(response, "CASO PARA ELIMINACION")
        self.assertContains(response, "ANA PEREZ")
        self.assertContains(response, "$25.00")
        self.assertContains(response, "Case Worker")

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_backoffice_password_reset_email_link_changes_password(self):
        self.login_with_mfa(self.superuser)

        response = self.client.post(
            reverse("backoffice:send_password_reset", args=[self.requester.pk])
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        match = re.search(r"https?://[^\s]+", mail.outbox[0].body)
        self.assertIsNotNone(match)
        reset_path = urlsplit(match.group(0)).path

        response = self.client.get(reset_path, follow=True)
        self.assertContains(response, 'name="new_password1"')
        confirm_path = response.request["PATH_INFO"]
        new_password = "Banders-Reset-Password-2026!"
        response = self.client.post(
            confirm_path,
            {
                "new_password1": new_password,
                "new_password2": new_password,
            },
        )

        self.assertRedirects(response, reverse("password_reset_complete"))
        self.requester.refresh_from_db()
        self.assertTrue(self.requester.check_password(new_password))

    def test_expired_password_reset_link_offers_a_new_request(self):
        response = self.client.get(
            reverse("password_reset_confirm", args=["invalid-uid", "invalid-token"])
        )

        self.assertContains(response, reverse("account_reset_password"))
