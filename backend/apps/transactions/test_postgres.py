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


@skipUnless(
    (os.getenv("DATABASE_URL") == "postgresql://ci:ci@localhost:5432/ci"
     and os.getenv("GITHUB_ACTIONS") == "true") or
    (os.getenv("FINANCEOS_TEST_DB") == "disposable" and
     os.getenv("DATABASE_URL", "").startswith("postgresql://financeci:") and
     os.getenv("DATABASE_URL", "").endswith("@127.0.0.1:55437/postgres")),
    "Requires disposable test database"
)
class LedgerFlow(SimpleTestCase):
    def test_email_login_and_ledger(self):
        self.assertEqual(self.client.get("/health/").json(), {"status": "healthy"})
        from uuid import uuid4
        credentials = {"email": f"{uuid4()}@example.invalid", "password": "CI-only-example-749"}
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
        other = self.client.post("/api/auth/register/", dict(credentials, email=f"{uuid4()}@example.invalid"),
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

    def test_review_workflow(self):
        from uuid import uuid4
        import csv
        from io import StringIO

        def post(path, expected=201, **data):
            response = self.client.post("/api/" + path + "/", data, content_type="application/json", **auth)
            self.assertEqual(response.status_code, expected, (path, response.status_code))
            return response.json()

        auth = {}
        def signup():
            return post("auth/register", email=f"{uuid4()}@example.invalid",
                        password=uuid4().hex)["tokens"]

        other = signup()
        auth = {"HTTP_AUTHORIZATION": "Bearer " + other["access"]}
        foreign = post("categories", name="Other")["id"]
        auth = {}
        tokens = signup()
        for _ in range(2):
            previous = tokens
            tokens = post("auth/refresh", 200, refresh=previous["refresh"])
            self.assertIn(self.client.post("/api/auth/refresh/", {"refresh": previous["refresh"]},
                                          content_type="application/json").status_code, (401, 403))
        auth = {"HTTP_AUTHORIZATION": "Bearer " + tokens["access"]}
        food = post("categories", name="Food", type="expense")["id"]
        travel = post("categories", name="Travel", type="expense")["id"]
        bank = post("payment-methods", name="Bank")["id"]
        wallet = post("payment-methods", name="Wallet")["id"]

        def entry(amount, date="2026-12-15", category=food, **fields):
            return post("transactions", amount=amount, date=date, title="Test", categoryId=category,
                        paymentMethodId=bank, **fields)

        entry(50, "2026-11-30")
        lunch = entry(80, "2026-12-01")["id"]
        entry(20, "2026-12-31")
        entry(40, category=travel)
        entry(30, status="pending")
        entry(1000, category="", type="income")
        entry(300, category="", type="transfer", tags=["to:" + wallet])
        entry(300, category="", type="transfer", tags=["to:" + bank], expected=400)
        entry(1, category=foreign, expected=400)
        for amount in ["0", "-1", "NaN", "3.456"]:
            entry(amount, expected=400)
        budget = dict(limit=150, categoryId=food, startDate="2026-12-01", endDate="2026-12-31")
        self.assertEqual(post("budgets", **budget)["spent"], 100)
        post("budgets", 409, **budget)
        self.assertEqual(self.client.get("/api/transactions/", **auth).json()["count"], 7)
        path = "/api/transactions/" + lunch + "/"
        self.assertEqual(self.client.put(path, {"categoryId": foreign}, content_type="application/json",
                                         **auth).status_code, 400)

        def verify(spent, balance):
            self.assertEqual(self.client.get("/api/budgets/", **auth).json()[0]["spent"], spent)
            overview = self.client.get("/api/analytics/overview/", **auth).json()
            self.assertEqual((overview["balance"], overview["transfer"]), (balance, 300))
            rows = list(csv.DictReader(StringIO(self.client.get("/api/reports/export/csv/", **auth)
                                                .content.decode("utf-8-sig"))))
            self.assertEqual(sum(float(x["Net contribution"]) for x in rows), balance)

        verify(100, 810)
        self.assertEqual(self.client.put(path, {"amount": "65"}, content_type="application/json",
                                         **auth).status_code, 200)
        verify(85, 825)
        self.assertEqual(self.client.delete(path, **auth).status_code, 200)
        verify(20, 890)
        post("auth/sessions", 200, action="logout")
        self.assertEqual(self.client.get("/api/transactions/", **auth).status_code, 401)
