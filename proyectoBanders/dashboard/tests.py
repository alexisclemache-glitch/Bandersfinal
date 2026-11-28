from django.test import TestCase
from django.urls import reverse

from proyectoBanders.clientes.models import Cliente
from proyectoBanders.expedientes.models import Expediente
from proyectoBanders.usuarios.models import UsuarioCustom


class DashboardRecentCasesTests(TestCase):
    def setUp(self):
        self.user = UsuarioCustom.objects.create_user(
            username="dashboard-user",
            email="dashboard-user@example.com",
            password="test-password",
            rol="abogado",
            esta_aprobado=True,
        )
        self.client.force_login(self.user)
        session = self.client.session
        session["mfa_authenticated"] = True
        session.save()

        self.expedientes = []
        for index in range(6):
            cliente = Cliente.objects.create(
                nombre=f"Cliente {index}",
                apellido="Prueba",
                rut=f"TEST-{index}",
                creado_por=self.user,
            )
            self.expedientes.append(
                Expediente.objects.create(
                    cliente=cliente,
                    creado_por=self.user,
                    titulo=f"Expediente {index}",
                )
            )

    def test_dashboard_shows_only_the_five_most_recent_cases(self):
        response = self.client.get(reverse("dashboard:index"))

        self.assertEqual(response.status_code, 200)
        recent_cases = list(response.context["casos_recientes"])
        self.assertEqual(len(recent_cases), 5)
        self.assertEqual(recent_cases[0], self.expedientes[-1])
        self.assertNotIn(self.expedientes[0], recent_cases)
