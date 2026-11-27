import os

from django import forms
from django.core.exceptions import ValidationError

from proyectoBanders.file_validation import validate_document_upload

from .models import LegalReference


class GeminiCredentialForm(forms.Form):
    api_key = forms.CharField(
        label="Clave API de Gemini",
        required=False,
        max_length=500,
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control",
                "autocomplete": "new-password",
                "placeholder": "Pega aquí tu clave API",
            },
            render_value=False,
        ),
    )
    eliminar_clave = forms.BooleanField(
        label="Eliminar mi clave personal",
        required=False,
    )

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get("api_key") and cleaned_data.get("eliminar_clave"):
            raise forms.ValidationError(
                "No puedes reemplazar y eliminar la clave en la misma operación."
            )
        return cleaned_data


class LegalReferenceForm(forms.ModelForm):
    titulo = forms.CharField(
        required=False,
        max_length=160,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Ej. Plantilla de demanda civil",
                "maxlength": 160,
            }
        ),
    )

    class Meta:
        model = LegalReference
        fields = ("titulo", "archivo")
        widgets = {
            "archivo": forms.FileInput(
                attrs={"class": "form-control", "accept": ".pdf,.docx"}
            ),
        }

    def clean_archivo(self):
        archivo = self.cleaned_data["archivo"]
        extension = os.path.splitext(archivo.name)[1].lower()
        if extension not in {".pdf", ".docx"}:
            raise ValidationError(
                "La biblioteca admite únicamente archivos PDF y DOCX."
            )
        validate_document_upload(archivo)
        return archivo

    def clean_titulo(self):
        return self.cleaned_data.get("titulo", "").strip()

    def clean(self):
        cleaned_data = super().clean()
        if not cleaned_data.get("titulo") and cleaned_data.get("archivo"):
            filename = os.path.splitext(
                os.path.basename(cleaned_data["archivo"].name)
            )[0]
            cleaned_data["titulo"] = filename[:160]
        return cleaned_data
