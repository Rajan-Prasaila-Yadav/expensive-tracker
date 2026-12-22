"""Run only with the disposable PostgreSQL service defined in CI."""
import os
from unittest import skipUnless
from unittest.mock import patch
from django.test import SimpleTestCase
from django.urls import Resolver404, resolve


class PublicResponses(SimpleTestCase):
    def test_email_sign_in_only(self):
        for prefix in ("/api/auth/", "/auth/"):
            for route in ("google", "forgot-password", "verify-otp", "reset-password"):
                with self.subTest(route=route), self.assertRaises(Resolver404):
                    resolve(prefix + route + "/")

    @patch("utils.prisma_client.get_prisma", side_effect=RuntimeError("test detail"))
    def test_health_failure_is_generic(self, _db):
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "unavailable"})


@skipUnless(os.getenv("DATABASE_URL") == "postgresql://ci:ci@localhost:5432/ci"
            and os.getenv("GITHUB_ACTIONS") == "true", "Requires disposable CI database")
class LedgerFlow(SimpleTestCase):
    def test_email_login_and_ledger(self):
        self.assertEqual(self.client.get("/health/").json(), {"status": "healthy"})
        credentials = {"email": "ledger@example.invalid", "password": "CI-only-example-749"}
        signup = self.client.post("/api/auth/register/", credentials, content_type="application/json")
        self.assertEqual(signup.status_code, 201)
        login = self.client.post("/api/auth/login/", credentials, content_type="application/json")
        self.assertEqual(login.status_code, 200)
        auth = {"HTTP_AUTHORIZATION": "Bearer " + login.json()["tokens"]["access"]}
        url = "/api/transactions/"
        record = {"title": "Notebook", "amount": "12.35", "date": "2026-01-20", "type": "expense"}
        created = self.client.post(url, record, content_type="application/json", **auth)
        self.assertEqual(created.status_code, 201)
        key = created.json()["id"]
        rows = self.client.get(url, **auth).json()["results"]
        self.assertEqual([(row["id"], row["amount"]) for row in rows], [(key, 12.35)])
        other = self.client.post("/api/auth/register/", dict(credentials, email="second@example.invalid"),
                                 content_type="application/json")
        self.assertEqual(other.status_code, 201)
        other_auth = {"HTTP_AUTHORIZATION": "Bearer " + other.json()["tokens"]["access"]}
        self.assertEqual(self.client.get(url, **other_auth).json()["results"], [])
        self.assertEqual(self.client.delete(url + key + "/", **auth).status_code, 200)
        self.assertEqual(self.client.get(url, **auth).json()["results"], [])

        change_url = "/api/auth/change-password/"
        change = {"newPassword": "Updated-CI-only-482"}
        incomplete = self.client.post(change_url, change, content_type="application/json", **auth)
        self.assertEqual(incomplete.status_code, 400)
        change["currentPassword"] = credentials["password"]
        updated = self.client.post(change_url, change, content_type="application/json", **auth)
        self.assertEqual(updated.status_code, 200)
        credentials["password"] = change["newPassword"]
        signed_in = self.client.post("/api/auth/login/", credentials, content_type="application/json")
        self.assertEqual(signed_in.status_code, 200)
