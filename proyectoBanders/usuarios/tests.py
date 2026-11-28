from django.contrib.auth import SESSION_KEY, get_user_model
from django.core import mail
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse

from allauth.account.models import EmailAddress, EmailConfirmationHMAC


class SignupEmailVerificationTests(TestCase):
    def test_signup_cannot_assign_the_administrator_role(self):
        response = self.client.post(
            reverse("usuarios:registro"),
            {
                "email": "attempt-admin@example.com",
                "first_name": "Nuevo",
                "last_name": "Administrador",
                "rol": "administrador",
                "password1": "Banders-Signup-Password-2026!",
                "password2": "Banders-Signup-Password-2026!",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            get_user_model().objects.filter(email="attempt-admin@example.com").exists()
        )

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_signup_sends_one_click_email_confirmation_before_admin_approval(self):
        email = "new-collaborator@example.com"
        response = self.client.post(
            reverse("usuarios:registro"),
            {
                "email": email,
                "first_name": "Nuevo",
                "last_name": "Colaborador",
                "rol": "abogado",
                "password1": "Banders-Signup-Password-2026!",
                "password2": "Banders-Signup-Password-2026!",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        user = get_user_model().objects.get(email=email)
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.assertFalse(user.esta_aprobado)
        address = EmailAddress.objects.get(user=user, email=email)
        self.assertFalse(address.verified)
        confirmation_key = EmailConfirmationHMAC(address).key
        self.assertIn(
            f"/accounts/confirm-email/{confirmation_key}/",
            mail.outbox[0].body,
        )

        confirm_url = reverse("account_confirm_email", args=[confirmation_key])
        response = self.client.get(confirm_url)
        self.assertContains(response, 'id="email-confirm-form"')
        self.assertContains(response, "form.requestSubmit()")

        self.client.post(confirm_url)
        address.refresh_from_db()
        user.refresh_from_db()
        self.assertTrue(address.verified)
        self.assertFalse(user.esta_aprobado)


class ExistingSuperuserVerificationTests(TestCase):
    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_existing_superuser_can_verify_email_before_first_login(self):
        email = "initial-superuser@example.com"
        user = get_user_model().objects.create_superuser(
            username="initial-superuser",
            email=email,
            password="Banders-Admin-Password-2026!",
            rol="administrador",
        )

        response = self.client.post(
            reverse("account_login"),
            {"login": email, "password": "Banders-Admin-Password-2026!"},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [email])
        address = EmailAddress.objects.get(user=user, email=email)
        confirmation_key = EmailConfirmationHMAC(address).key
        confirm_url = reverse("account_confirm_email", args=[confirmation_key])
        self.client.get(confirm_url)
        self.client.post(confirm_url)

        address.refresh_from_db()
        self.assertTrue(address.verified)


class AccountPasswordResetTests(TestCase):
    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_self_service_password_reset_sends_email_for_verified_account(self):
        user = get_user_model().objects.create_user(
            username="reset-user",
            email="reset-user@example.com",
            password="Original-Password-2026!",
            first_name="Reset",
            last_name="User",
            rol="abogado",
            esta_aprobado=True,
        )
        EmailAddress.objects.create(
            user=user,
            email=user.email,
            primary=True,
            verified=True,
        )

        response = self.client.post(
            reverse("account_reset_password"),
            {"email": user.email},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(user.email, mail.outbox[0].to)


class SingleAdministratorTests(TestCase):
    def test_superuser_creation_enforces_the_administrator_role(self):
        user = get_user_model().objects.create_superuser(
            username="canonical-admin",
            email="canonical-admin@example.com",
            password="Banders-Admin-Password-2026!",
            rol="abogado",
        )

        self.assertEqual(user.rol, "administrador")

    def test_database_rejects_a_second_superuser(self):
        user_model = get_user_model()
        user_model.objects.create_superuser(
            username="first-admin",
            email="first-admin@example.com",
            password="Banders-Admin-Password-2026!",
            rol="administrador",
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                user_model.objects.create_superuser(
                    username="second-admin",
                    email="second-admin@example.com",
                    password="Banders-Admin-Password-2026!",
                    rol="administrador",
                )

    def test_database_rejects_administrator_role_for_regular_user(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                get_user_model().objects.create_user(
                    username="regular-admin-role",
                    email="regular-admin-role@example.com",
                    password="Banders-User-Password-2026!",
                    rol="administrador",
                )


class GlobalFooterTests(TestCase):
    def test_shared_footer_is_rendered_once_on_auth_pages(self):
        response = self.client.get(reverse("account_login"))

        self.assertContains(
            response,
            "Consorcio Jurídico Contable Banders. Todos los derechos reservados.",
        )
        self.assertEqual(
            response.content.count(b"Todos los derechos reservados."),
            1,
        )
