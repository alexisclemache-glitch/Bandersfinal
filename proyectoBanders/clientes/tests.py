import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import RequestFactory, SimpleTestCase, TestCase
from django.urls import reverse

from proyectoBanders.expedientes.models import Expediente
from .forms import ClienteForm
from .models import Cliente
from .views import delete_document


class ClienteDocumentDeleteTests(SimpleTestCase):
    def test_ajax_delete_returns_json_without_redirect(self):
        request = RequestFactory().post(
            '/clientes/documento/12/eliminar/',
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
            HTTP_ACCEPT='application/json',
        )
        request.user = SimpleNamespace(is_authenticated=True)
        document = SimpleNamespace(
            cliente=SimpleNamespace(id=5),
            delete=Mock(),
        )

        with patch('proyectoBanders.clientes.views.get_object_or_404', return_value=document):
            response = delete_document(request, pk=12)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.content), {'success': True})
        document.delete.assert_called_once_with()


class ClienteFormValidationTests(TestCase):
    def valid_data(self, **overrides):
        data = {
            'nombre': ' ana maria ',
            'apellido': ' pérez ',
            'rut': '0605675899',
            'email': '   ',
            'estado_operativo': 'activo',
        }
        data.update(overrides)
        return data

    def test_normalizes_names_and_stores_blank_email_as_null(self):
        form = ClienteForm(data=self.valid_data())

        self.assertTrue(form.is_valid(), form.errors)
        cliente = form.save()

        self.assertEqual(cliente.nombre, 'ANA MARIA')
        self.assertEqual(cliente.apellido, 'PÉREZ')
        self.assertIsNone(cliente.email)

    def test_rejects_duplicate_identification_and_case_insensitive_email(self):
        existing = Cliente.objects.create(
            nombre='CLIENTE',
            apellido='EXISTENTE',
            rut='0605675899',
            email='persona@example.com',
        )

        duplicate_rut = ClienteForm(data=self.valid_data(email=''))
        self.assertFalse(duplicate_rut.is_valid())
        self.assertIn('rut', duplicate_rut.errors)

        duplicate_email = ClienteForm(data=self.valid_data(
            rut='0606006066',
            email=' PERSONA@EXAMPLE.COM ',
        ))
        self.assertFalse(duplicate_email.is_valid())
        self.assertIn('email', duplicate_email.errors)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Cliente.objects.create(
                    nombre='OTRO',
                    apellido='CLIENTE',
                    rut='0606006066',
                    email=existing.email.upper(),
                )


class ClienteDeleteProtectionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username='client-delete-test',
            email='client-delete-test@example.com',
            password='test-password',
            rol='abogado',
            esta_aprobado=True,
        )
        cls.cliente = Cliente.objects.create(
            nombre='CLIENTE',
            apellido='CON CASO',
            rut='0605675777',
        )
        cls.expediente = Expediente.objects.create(
            cliente=cls.cliente,
            titulo='CASO PROTEGIDO',
        )

    def test_client_with_case_cannot_bypass_expediente_approval(self):
        self.client.force_login(self.user)
        session = self.client.session
        session['mfa_authenticated'] = True
        session.save()

        response = self.client.post(
            reverse('clientes:delete', args=[self.cliente.pk])
        )

        self.assertRedirects(
            response,
            reverse('clientes:detail', args=[self.cliente.pk]),
        )
        self.assertTrue(Cliente.objects.filter(pk=self.cliente.pk).exists())
        self.assertTrue(Expediente.objects.filter(pk=self.expediente.pk).exists())
