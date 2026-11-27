from django import forms
from django.db.models.functions import Lower
from .models import Cliente  # Cliente sí está en esta carpeta

# --- IMPORTACIÓN CRÍTICA ---
# Si tu app de expedientes se llama 'expedientes', cámbialo aquí:
from proyectoBanders.expedientes.models import Expediente

class ClienteForm(forms.ModelForm):
    class Meta:
        model = Cliente
        fields = [
            'nombre', 'apellido', 'rut', 'email', 'telefono',
            'foto', 'esta_activo', 'estado_civil',
            'provincia', 'canton', 'direccion', 'estado_operativo'
        ]
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control rounded-3 bg-light border-0 px-3'}),
            'apellido': forms.TextInput(attrs={'class': 'form-control rounded-3 bg-light border-0 px-3'}),
            'rut': forms.TextInput(attrs={
                'class': 'form-control rounded-3 bg-light border-0 px-3',
                'placeholder': 'Ej: 172345678-9'
            }),
            'email': forms.EmailInput(attrs={'class': 'form-control rounded-3 bg-light border-0 px-3'}),
            'telefono': forms.TextInput(attrs={'class': 'form-control rounded-3 bg-light border-0 px-3'}),
            'foto': forms.ClearableFileInput(attrs={
                'class': 'form-control rounded-3 bg-light border-0 px-3',
                'id': 'input-foto'  # Agregado para que el JS de previsualización funcione
            }),
            'esta_activo': forms.CheckboxInput(attrs={'class': 'form-check-input', 'id': 'id_esta_activo'}),
            'estado_civil': forms.Select(attrs={'class': 'form-select rounded-3 bg-light border-0 px-3'}),
            'provincia': forms.Select(attrs={'class': 'form-select rounded-3 bg-light border-0 px-3'}),
            'canton': forms.TextInput(attrs={'class': 'form-control rounded-3 bg-light border-0 px-3'}),
            'direccion': forms.Textarea(attrs={
                'class': 'form-control rounded-3 bg-light border-0 px-3',
                'rows': 2,
                'placeholder': 'Ingrese la dirección domiciliaria completa...'
            }),
            'estado_operativo': forms.Select(attrs={'class': 'form-select rounded-3 bg-light border-0 px-3'}),
        }

    def clean_nombre(self):
        return self.cleaned_data['nombre'].strip().upper()

    def clean_apellido(self):
        return self.cleaned_data['apellido'].strip().upper()

    def clean_rut(self):
        rut = self.cleaned_data['rut'].strip().upper()
        existing = Cliente.objects.filter(rut__iexact=rut)
        if self.instance.pk:
            existing = existing.exclude(pk=self.instance.pk)
        if existing.exists():
            raise forms.ValidationError('Ya existe un cliente con esta cédula / RUC.')
        return rut

    def clean_email(self):
        email = (self.cleaned_data.get('email') or '').strip().lower()
        if not email:
            return None

        existing = Cliente.objects.annotate(email_normalizado=Lower('email')).filter(
            email_normalizado=email
        )
        if self.instance.pk:
            existing = existing.exclude(pk=self.instance.pk)
        if existing.exists():
            raise forms.ValidationError('Este correo ya está registrado para otro cliente.')
        return email


class ExpedienteForm(forms.ModelForm):
    class Meta:
        model = Expediente
        fields = [
            'cliente', 'titulo', 'numero_proceso',
            'tipo_expediente', 'estado', 'prioridad', 'descripcion'
        ]
        widgets = {
            'cliente': forms.Select(attrs={'class': 'form-select rounded-3 bg-light border-0 px-3 shadow-sm'}),
            'titulo': forms.TextInput(attrs={
                'class': 'form-control rounded-3 bg-light border-0 px-3',
                'placeholder': 'Ej: Demanda de Alimentos - Pérez'
            }),
            'numero_proceso': forms.TextInput(attrs={
                'class': 'form-control rounded-3 bg-light border-0 px-3',
                'placeholder': 'Ej: 17203-2024-00123'
            }),
            'tipo_expediente': forms.Select(attrs={'class': 'form-select rounded-3 bg-light border-0 px-3 shadow-sm'}),
            'estado': forms.Select(attrs={'class': 'form-select rounded-3 bg-light border-0 px-3 shadow-sm'}),
            'prioridad': forms.Select(attrs={'class': 'form-select rounded-3 bg-light border-0 px-3 shadow-sm'}),
            'descripcion': forms.Textarea(attrs={
                'class': 'form-control rounded-3 bg-light border-0 px-3',
                'rows': 3,
                'placeholder': 'Breve resumen de la situación inicial...'
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Solo mostrar clientes activos en el dropdown
        self.fields['cliente'].empty_label = "Seleccione un cliente..."
        self.fields['cliente'].queryset = Cliente.objects.filter(esta_activo=True)