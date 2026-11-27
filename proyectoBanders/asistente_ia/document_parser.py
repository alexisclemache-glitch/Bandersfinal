from zipfile import BadZipFile, ZipFile
from xml.etree import ElementTree

from django.core.exceptions import ValidationError
from pypdf import PdfReader
from pypdf.errors import EmptyFileError, FileNotDecryptedError, PdfReadError

MAX_EXTRACTED_CHARACTERS = 250_000
MAX_PDF_PAGES = 100
MAX_DOCX_XML_SIZE = 10 * 1024 * 1024
WORD_NAMESPACE = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def extract_reference_text(upload):
    extension = upload.name.rsplit(".", 1)[-1].lower()
    if extension == "pdf":
        return _extract_pdf_text(upload)
    if extension == "docx":
        return _extract_docx_text(upload)
    raise ValidationError("La biblioteca admite únicamente archivos PDF y DOCX.")


def _extract_pdf_text(upload):
    try:
        reader = PdfReader(upload, strict=False)
        if reader.is_encrypted:
            raise ValidationError(
                "El PDF está protegido con contraseña y no se puede indexar."
            )
        if len(reader.pages) > MAX_PDF_PAGES:
            raise ValidationError(
                f"El PDF supera el límite de {MAX_PDF_PAGES} páginas para referencias."
            )
        text_parts = []
        character_count = 0
        for page in reader.pages:
            page_text = page.extract_text() or ""
            remaining = MAX_EXTRACTED_CHARACTERS - character_count
            if remaining <= 0:
                break
            text_parts.append(page_text[:remaining])
            character_count += min(len(page_text), remaining)
    except ValidationError:
        raise
    except (EmptyFileError, FileNotDecryptedError, PdfReadError, OSError, ValueError) as exc:
        raise ValidationError(
            "No se pudo leer el PDF. Verifica que el archivo no esté dañado."
        ) from exc

    text = "\n".join(part.strip() for part in text_parts if part.strip()).strip()
    if not text:
        raise ValidationError(
            "El PDF no contiene texto seleccionable. Los documentos escaneados requieren OCR y no se pueden usar como referencia todavía."
        )
    return text


def _extract_docx_text(upload):
    try:
        with ZipFile(upload) as archive:
            document = archive.getinfo("word/document.xml")
            if document.file_size > MAX_DOCX_XML_SIZE:
                raise ValidationError(
                    "El contenido descomprimido del DOCX supera el límite permitido."
                )
            root = ElementTree.fromstring(archive.read(document))
    except ValidationError:
        raise
    except (BadZipFile, KeyError, ElementTree.ParseError, OSError) as exc:
        raise ValidationError(
            "No se pudo leer el DOCX. Verifica que el archivo no esté dañado."
        ) from exc

    paragraphs = []
    character_count = 0
    for paragraph in root.iter(f"{WORD_NAMESPACE}p"):
        text = "".join(
            element.text or ""
            for element in paragraph.iter(f"{WORD_NAMESPACE}t")
        ).strip()
        if not text:
            continue
        remaining = MAX_EXTRACTED_CHARACTERS - character_count
        if remaining <= 0:
            break
        text = text[:remaining]
        paragraphs.append(text)
        character_count += len(text)

    extracted_text = "\n".join(paragraphs).strip()
    if not extracted_text:
        raise ValidationError("El DOCX no contiene texto que pueda usarse como referencia.")
    return extracted_text


def build_reference_context(references):
    sections = []
    remaining = 50_000
    for reference in references:
        if remaining <= 0:
            break
        document_text = reference.texto_extraido[: min(12_000, remaining)]
        sections.append(
            f"FUENTE: {reference.titulo} ({reference.nombre_original})\n"
            f"CONTENIDO:\n{document_text}"
        )
        remaining -= len(document_text)
    return "\n\n---\n\n".join(sections)
