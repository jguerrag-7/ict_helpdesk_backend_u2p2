import os
from io import StringIO
from unittest.mock import patch

from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import Role, User
from apps.core.management.commands.seed_ticket_data import TicketDataSeeder


@override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)
class PublicEndpointTests(APITestCase):
    """Pruebas de los servicios públicos y los encabezados de seguridad."""

    def setUp(self):
        cache.clear()

    def test_health(self):
        self.assertEqual(self.client.get("/api/health/").data["status"], "ok")

    def test_brand_exposes_name_palette_and_assets(self):
        data = self.client.get("/api/brand/").data
        self.assertEqual(data["name"], "J&G Mesa de Ayuda TI")
        self.assertEqual(data["palette"]["marino"], "#162759")
        self.assertTrue(data["assets"]["logo_horizontal"].endswith("/static/brand/logo-horizontal.png"))

    def test_security_headers(self):
        response = self.client.get("/api/health/")
        self.assertEqual(response["X-Frame-Options"], "DENY")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertIn("default-src 'self'", response["Content-Security-Policy"])
        self.assertEqual(response["Cache-Control"], "no-store")

    def test_not_found_returns_json(self):
        response = self.client.get("/api/does-not-exist/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_malformed_json_returns_spanish_message(self):
        response = self.client.post("/api/auth/login/", data="{mal", content_type="application/json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("No pudimos leer", response.data["detail"])


class TicketDataCommandTests(TestCase):
    """Pruebas de la carga de cuentas cuando todavía no existen los modelos de tickets."""

    PASSWORD = "Clave-De-Prueba-2026"

    def load(self, password=PASSWORD):
        """Ejecuta el comando como si la app de tickets no existiera y devuelve su salida."""
        output = StringIO()
        with (
            patch.dict(os.environ, {"DEMO_USERS_PASSWORD": password}),
            patch.object(TicketDataSeeder, "find_models", return_value=(None, None)),
        ):
            call_command("seed_ticket_data", stdout=output)
        return output.getvalue()

    def test_creates_accounts_and_warns_without_models(self):
        output = self.load()
        roles = {user.username: user.role for user in User.objects.all()}
        self.assertEqual(
            roles,
            {
                "usuario1": Role.USER,
                "usuario2": Role.USER,
                "tecnico1": Role.TECHNICIAN,
                "tecnico2": Role.TECHNICIAN,
            },
        )
        self.assertIn("No se cargaron los tickets", output)

    def test_repeating_restores_accounts(self):
        self.load()
        user = User.objects.get(username="usuario1")
        user.email = "otro@soporteti.test"
        user.is_active = False
        user.set_password("Otra-Clave-2026")
        user.save()
        user.assign_role(Role.SUPERVISOR)

        self.load()
        restored = User.objects.get(pk=user.pk)
        self.assertEqual(User.objects.count(), 4)
        self.assertEqual(restored.email, "usuario1@soporteti.test")
        self.assertTrue(restored.is_active)
        self.assertTrue(restored.check_password(self.PASSWORD))
        self.assertEqual(restored.role, Role.USER)

    def test_requires_password(self):
        with self.assertRaisesMessage(CommandError, "DEMO_USERS_PASSWORD"):
            self.load(password="")
