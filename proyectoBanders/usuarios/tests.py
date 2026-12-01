from importlib import import_module
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import SESSION_KEY, get_user_model
from django.core import mail
from django.db import IntegrityError, connection, transaction
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from allauth.account.models import EmailAddress, EmailConfirmationHMAC
from allauth.core import context as allauth_context

from .adapter import AprobacionAdminAdapter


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


class VerifiedAccountLoginAndTimeoutTests(TestCase):
    def test_email_timeout_is_configured(self):
        self.assertIsInstance(settings.EMAIL_TIMEOUT, int)
        self.assertGreater(settings.EMAIL_TIMEOUT, 0)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_verified_existing_user_logs_in_directly_to_mfa_without_sending_email(self):
        user = get_user_model().objects.create_user(
            username="existing-verified",
            email="existing-verified@example.com",
            password="Banders-Existing-Password-2026!",
            first_name="Existing",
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
            reverse("account_login"),
            {"login": user.email, "password": "Banders-Existing-Password-2026!"},
            follow=True,
        )

        self.assertEqual(len(mail.outbox), 0)
        self.assertRedirects(response, reverse("abogados:mfa_verificar"))

    def test_migration_marks_existing_users_as_verified(self):
        user = get_user_model().objects.create_user(
            username="legacy-user",
            email="Legacy-User@example.com",
            password="Banders-Legacy-Password-2026!",
            first_name="Legacy",
            last_name="User",
            rol="abogado",
            esta_aprobado=True,
        )
        migration_module = import_module(
            "proyectoBanders.usuarios.migrations.0010_verify_existing_account_emails"
        )
        from django.apps import apps

        with connection.schema_editor() as schema_editor:
            migration_module.verify_existing_account_emails(apps, schema_editor)

        address = EmailAddress.objects.get(user=user, email="legacy-user@example.com")
        self.assertTrue(address.verified)
        self.assertTrue(address.primary)

    def test_adapter_send_mail_handles_smtp_timeout_without_crashing(self):
        request = RequestFactory().post(reverse("account_login"))

        with allauth_context.request_context(request), patch(
            "allauth.account.adapter.DefaultAccountAdapter.send_mail",
            side_effect=TimeoutError("SMTP timed out"),
        ), patch("django.contrib.messages.warning") as warning_mock:
            adapter = AprobacionAdminAdapter()
            adapter.send_mail(
                "account/email/email_confirmation",
                "timeout@example.com",
                {},
            )

        warning_mock.assert_called_once()
