import os
import zipfile

from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError

MAX_UPLOAD_SIZE = 10 * 1024 * 1024
DOCUMENT_EXTENSIONS = {".pdf", ".doc", ".docx"}
IMAGE_FORMATS = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
    ".webp": "WEBP",
}


def validate_document_upload(upload):
    if upload.size > MAX_UPLOAD_SIZE:
        raise ValidationError("El archivo no puede superar 10 MB.")

    extension = os.path.splitext(upload.name)[1].lower()
    if extension in IMAGE_FORMATS:
        validate_image_upload(upload)
        return
    if extension not in DOCUMENT_EXTENSIONS:
        raise ValidationError("Solo se permiten archivos PDF, DOC, DOCX o imágenes JPG, PNG y WEBP.")

    try:
        upload.seek(0)
        if extension == ".pdf":
            valid = upload.read(5) == b"%PDF-"
        elif extension == ".doc":
            valid = upload.read(8) == bytes.fromhex("D0CF11E0A1B11AE1")
        else:
            with zipfile.ZipFile(upload) as archive:
                entries = set(archive.namelist())
                valid = {
                    "[Content_Types].xml",
                    "word/document.xml",
                }.issubset(entries)
    except (OSError, EOFError, RuntimeError, zipfile.BadZipFile, zipfile.LargeZipFile):
        valid = False
    finally:
        upload.seek(0)

    if not valid:
        raise ValidationError("El contenido no coincide con un documento PDF, DOC o DOCX válido.")


def validate_image_upload(upload):
    if upload.size > MAX_UPLOAD_SIZE:
        raise ValidationError("La imagen no puede superar 10 MB.")

    extension = os.path.splitext(upload.name)[1].lower()
    expected_format = IMAGE_FORMATS.get(extension)
    if expected_format is None:
        raise ValidationError("Solo se permiten imágenes JPG, PNG o WEBP.")

    try:
        upload.seek(0)
        with Image.open(upload) as image:
            if image.format != expected_format:
                raise ValidationError("El contenido no coincide con el formato de imagen indicado.")
            image.verify()
    except (
        OSError,
        UnidentifiedImageError,
        SyntaxError,
        Image.DecompressionBombError,
    ) as exc:
        raise ValidationError("El archivo no es una imagen válida.") from exc
    finally:
        upload.seek(0)
