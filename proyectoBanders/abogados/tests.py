import io
import json
import os
import tempfile
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from PIL import Image

from proyectoBanders.file_validation import MAX_UPLOAD_SIZE, optimize_uploaded_image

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


class UploadLimitsAndImageOptimizationTests(SimpleTestCase):
    def test_upload_limit_is_25_mb(self):
        expected = 25 * 1024 * 1024
        self.assertEqual(MAX_UPLOAD_SIZE, expected)
        self.assertEqual(settings.DATA_UPLOAD_MAX_MEMORY_SIZE, expected)

    def test_optimize_uploaded_image_resizes_and_converts_to_webp(self):
        raw = io.BytesIO()
        Image.new('RGB', (2000, 1500), color='navy').save(raw, format='JPEG')
        upload = SimpleUploadedFile('avatar.jpg', raw.getvalue(), content_type='image/jpeg')

        optimized = optimize_uploaded_image(upload, max_size=(600, 600))

        self.assertTrue(optimized.name.endswith('.webp'))
        self.assertEqual(optimized.content_type, 'image/webp')
        optimized.seek(0)
        with Image.open(optimized) as img:
            self.assertEqual(img.format, 'WEBP')
            self.assertLessEqual(img.width, 600)
            self.assertLessEqual(img.height, 600)

    def test_protected_media_sets_private_cache_headers_and_returns_304(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            image_path = os.path.join(tmp_dir, 'foto.webp')
            Image.new('RGB', (100, 100), color='teal').save(image_path, format='WEBP')

            with override_settings(MEDIA_ROOT=tmp_dir):
                request = RequestFactory().get('/ver-archivo/foto.webp')
                request.user = SimpleNamespace(
                    is_authenticated=True,
                    is_superuser=True,
                    esta_aprobado=True,
                )
                request.session = {'mfa_authenticated': True}

                response = media_protegido(request, 'foto.webp')
                try:
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response['Cache-Control'], 'private, max-age=3600')
                    self.assertIn('Last-Modified', response)
                    last_modified = response['Last-Modified']
                finally:
                    response.close()

                cached_request = RequestFactory().get(
                    '/ver-archivo/foto.webp',
                    HTTP_IF_MODIFIED_SINCE=last_modified,
                )
                cached_request.user = request.user
                cached_request.session = request.session

                cached_response = media_protegido(cached_request, 'foto.webp')
                self.assertEqual(cached_response.status_code, 304)
                self.assertEqual(cached_response['Cache-Control'], 'private, max-age=3600')
