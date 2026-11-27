import os
import uuid

from django.db import models
from django.db import transaction
from django.conf import settings
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .storage import private_assistant_storage


def legal_reference_upload_path(instance, filename):
    extension = os.path.splitext(filename)[1].lower()
    return f"assistant_references/{instance.usuario_id}/{uuid.uuid4().hex}{extension}"


class NotebookLegal(models.Model):
    # Cambiamos 'User' por settings.AUTH_USER_MODEL
    abogado = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE
    )
    titulo_caso = models.CharField(max_length=255)
    contenido_escrito = models.TextField()
    archivo_adjunto = models.FileField(upload_to='legal_files/', null=True, blank=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.titulo_caso


class GeminiCredential(models.Model):
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="gemini_credential",
    )
    api_key_encrypted = models.TextField()
    actualizada_en = models.DateTimeField(auto_now=True)

    def set_api_key(self, api_key):
        from .crypto import encrypt_api_key

        self.api_key_encrypted = encrypt_api_key(api_key)

    def get_api_key(self):
        from .crypto import decrypt_api_key

        return decrypt_api_key(self.api_key_encrypted)

    def __str__(self):
        return f"Gemini credential for user {self.usuario_id}"


class LegalReference(models.Model):
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="legal_references",
    )
    titulo = models.CharField(max_length=160)
    archivo = models.FileField(
        upload_to=legal_reference_upload_path,
        storage=private_assistant_storage,
    )
    nombre_original = models.CharField(max_length=255)
    texto_extraido = models.TextField()
    fecha_subida = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha_subida"]

    def __str__(self):
        return self.titulo


@receiver(post_delete, sender=LegalReference)
def remove_legal_reference_file(sender, instance, **kwargs):
    if instance.archivo:
        storage = instance.archivo.storage
        file_name = instance.archivo.name
        transaction.on_commit(
            lambda storage=storage, file_name=file_name: storage.delete(file_name)
        )