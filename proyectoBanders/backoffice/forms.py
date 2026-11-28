from django import forms

from proyectoBanders.abogados.models import Perfil
from proyectoBanders.usuarios.models import UsuarioCustom


class CollaboratorAdminForm(forms.ModelForm):
    ciudad = forms.CharField(max_length=100, required=False)

    class Meta:
        model = UsuarioCustom
        fields = ("rol", "esta_aprobado", "is_active")
        widgets = {
            "rol": forms.Select(attrs={"class": "form-select form-select-sm"}),
            "esta_aprobado": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.is_superuser:
            self.fields["rol"].disabled = True
        else:
            self.fields["rol"].choices = [
                choice
                for choice in self.fields["rol"].choices
                if choice[0] != "administrador"
            ]
        perfil = Perfil.objects.filter(user=self.instance).first()
        self.fields["ciudad"].initial = perfil.ciudad if perfil else ""
        self.fields["ciudad"].widget.attrs.update(
            {"class": "form-control form-control-sm", "placeholder": "Ciudad o sede"}
        )

    def save(self, commit=True):
        usuario = super().save(commit=commit)
        if commit:
            perfil, _ = Perfil.objects.get_or_create(user=usuario)
            perfil.ciudad = self.cleaned_data["ciudad"].strip()
            perfil.save(update_fields=["ciudad"])
        return usuario
