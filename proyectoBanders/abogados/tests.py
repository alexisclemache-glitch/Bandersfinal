import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import RequestFactory, SimpleTestCase, TestCase

from .forms import PerfilForm
from .models import Perfil
from .views import documento_adjunto_delete, media_protegido


class PerfilFotoTests(SimpleTestCase):
    def test_missing_profile_photo_uses_existing_static_fallback(self):
        perfil = Perfil()
        perfil.foto.name = 'perfiles/fotos/favicon.ico'

        with patch.object(perfil.foto.storage, 'exists', return_value=False):
            self.assertFalse(perfil.foto_disponible)
            self.assertEqual(
                perfil.get_foto_url,
                f'{settings.STATIC_URL}images/users/user-dummy.jpg.jpg'
            )

    def test_protected_media_requires_mfa(self):
        request = RequestFactory().get('/ver-archivo/perfiles/documentos/private.pdf')
        request.user = SimpleNamespace(
            is_authenticated=True,
            is_superuser=False,
            esta_aprobado=True,
        )
        request.session = {}

        response = media_protegido(
            request,
            'perfiles/documentos/private.pdf',
        )

        self.assertEqual(response.status_code, 403)


class DocumentoAdjuntoDeleteTests(SimpleTestCase):
    def test_ajax_delete_returns_json_without_redirect(self):
        request = RequestFactory().post(
            '/abogados/archivo/borrar/12/',
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
            HTTP_ACCEPT='application/json',
        )
        request.user = SimpleNamespace(is_authenticated=True, is_superuser=True)
        document = SimpleNamespace(
            perfil=SimpleNamespace(pk=5, user=SimpleNamespace(pk=9)),
            delete=Mock(),
        )

        with patch('proyectoBanders.abogados.views.get_object_or_404', return_value=document):
            response = documento_adjunto_delete(request, pk=12)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.content), {'success': True})
        document.delete.assert_called_once_with()


class PerfilRegistroProfesionalTests(TestCase):
    def test_profile_form_saves_professional_registration_number(self):
        user = get_user_model().objects.create_user(
            username='registro-profesional-test',
            email='registro-profesional-test@example.com',
            password='test-password',
        )
        perfil, _ = Perfil.objects.get_or_create(user=user)
        form = PerfilForm(
            data={
                'especialidad': 'Abogado Jurídico',
                'numero_registro_abogado': '000123-EC',
            },
            instance=perfil,
        )

        self.assertTrue(form.is_valid(), form.errors)
        perfil = form.save()

        self.assertEqual(perfil.numero_registro_abogado, '000123-EC')
