from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase

from proyectoBanders.clientes.models import Cliente
from proyectoBanders.expedientes.models import Expediente

from .models import Pago
from .views import lista_pagos


class PaymentListSearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username='payments-test',
            email='payments-test@example.com',
            password='test-password',
            first_name='Test',
            last_name='Operator',
            rol='abogado',
        )
        cliente = Cliente.objects.create(
            nombre='ANA MARIA',
            apellido='PEREZ SILVA',
            rut='0605675899',
        )
        expediente = Expediente.objects.create(
            cliente=cliente,
            titulo='ASESORIA DE PRUEBA',
        )
        cls.pago = Pago.objects.create(
            expediente=expediente,
            total_deuda='100.00',
            transaccion_id='TXN-15ADF1B8',
        )

    def get_search_response(self, query):
        request = RequestFactory().get('/pagos/', {'q': query})
        request.user = self.user
        return lista_pagos(request)

    def test_search_matches_customer_name_identification_reference_and_payment_id(self):
        for query in ('ANA MARIA PEREZ SILVA', '0605', '15ADF1', str(self.pago.pk)):
            with self.subTest(query=query):
                response = self.get_search_response(query)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'TXN-15ADF1B8')

    def test_search_does_not_return_unrelated_payments(self):
        response = self.get_search_response('NO EXISTE')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'No se encontraron registros.')
        self.assertNotContains(response, 'TXN-15ADF1B8')
