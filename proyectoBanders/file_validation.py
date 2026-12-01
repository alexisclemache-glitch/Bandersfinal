import io
import os
import zipfile

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import InMemoryUploadedFile
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD_SIZE = 25 * 1024 * 1024
DOCUMENT_EXTENSIONS = {".pdf", ".doc", ".docx"}
IMAGE_FORMATS = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
    ".webp": "WEBP",
}


def validate_document_upload(upload):
    if upload.size > MAX_UPLOAD_SIZE:
        raise ValidationError("El archivo no puede superar 25 MB.")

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
        raise ValidationError("La imagen no puede superar 25 MB.")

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


def optimize_uploaded_image(upload, max_size=(600, 600), quality=82):
    """Valida, corrige orientación, redimensiona y convierte la imagen a WebP ligero."""
    validate_image_upload(upload)

    upload.seek(0)
    with Image.open(upload) as image:
        transposed = ImageOps.exif_transpose(image)
        has_alpha = transposed.mode in ("RGBA", "LA") or (
            transposed.mode == "P" and "transparency" in transposed.info
        )
        converted = transposed.convert("RGBA" if has_alpha else "RGB")
        converted.thumbnail(max_size, Image.Resampling.LANCZOS)

        buffer = io.BytesIO()
        converted.save(buffer, format="WEBP", quality=quality, method=4)

    size = buffer.tell()
    buffer.seek(0)
    base_name = os.path.splitext(os.path.basename(upload.name))[0] or "imagen"
    return InMemoryUploadedFile(
        file=buffer,
        field_name=getattr(upload, "field_name", None),
        name=f"{base_name}.webp",
        content_type="image/webp",
        size=size,
        charset=None,
    )
