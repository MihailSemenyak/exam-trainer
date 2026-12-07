from unittest.mock import patch
import subprocess

from django.db import OperationalError
from django.test import TestCase
from django.urls import reverse

from .db_readiness import database_status


class InfrastructureTests(TestCase):
    def test_database_with_applied_schema_is_ready(self):
        response = self.client.get(reverse("readiness"))
        self.assertEqual(response.status_code, 200)
        self.assertJSONEqual(response.content, {"status": "ready"})
        self.assertIn("no-store", response.headers["Cache-Control"])

    def test_missing_migration_makes_instance_unready(self):
        with patch("django.db.migrations.executor.MigrationExecutor") as executor:
            executor.return_value.migration_plan.return_value = [object()]
            self.assertEqual(database_status(), "migrations_pending")
        with patch("config.views.subprocess.run", return_value=subprocess.CompletedProcess(
            args=[], returncode=0, stdout='{"status":"migrations_pending"}')):
            response = self.client.get(reverse("readiness"))
        self.assertEqual(response.status_code, 503)
        self.assertJSONEqual(response.content, {"status": "migrations_pending"})

    def test_database_failure_does_not_disclose_connection_details(self):
        with patch("django.db.migrations.executor.MigrationExecutor", side_effect=OperationalError("private-connection-detail")):
            self.assertEqual(database_status(), "unavailable")
        with patch("config.views.subprocess.run", side_effect=subprocess.TimeoutExpired(
            cmd="private-connection-detail", timeout=4)):
            response = self.client.get(reverse("readiness"))
        self.assertEqual(response.status_code, 503)
        self.assertNotContains(response, "private-connection-detail", status_code=503)
        self.assertJSONEqual(response.content, {"status": "unavailable"})

    def test_unexpected_probe_output_is_not_exposed(self):
        with patch("config.views.subprocess.run", return_value=subprocess.CompletedProcess(
            args=[], returncode=0, stdout='{"status":"private-detail"}')):
            response = self.client.get(reverse("readiness"))
        self.assertEqual(response.status_code, 503)
        self.assertJSONEqual(response.content, {"status": "unavailable"})

    def test_readiness_does_not_depend_on_disposable_cache(self):
        with self.settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache",
                                             "LOCATION": "redis://127.0.0.1:1/0"}}):
            self.assertEqual(self.client.get(reverse("readiness")).status_code, 200)

    def test_home_and_health_do_not_accept_state_changing_methods(self):
        self.assertContains(self.client.get(reverse("home")), "Экзаменатор")
        self.assertEqual(self.client.post(reverse("home")).status_code, 405)
        self.assertEqual(self.client.post(reverse("readiness")).status_code, 405)
