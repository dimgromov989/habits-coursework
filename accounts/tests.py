from django.test import override_settings
from drf_spectacular.generators import SchemaGenerator
from drf_spectacular.validation import validate_schema
from rest_framework.test import APITestCase

from .models import User

PASSWORD = "Strong!RiverPassword927"


class AccountTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            "alice", "alice@example.com", PASSWORD
        )

    def test_registration_password_hash_and_duplicate_fields(self):
        data = {
            "username": "bob",
            "email": "BOB@example.com",
            "password": PASSWORD,
        }
        response = self.client.post("/api/users/register/", data)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertNotIn("password", response.data)
        user = User.objects.get(username="bob")
        self.assertEqual(user.email, "bob@example.com")
        self.assertTrue(user.check_password(PASSWORD))
        for payload in (
            {**data, "username": "new"},
            {**data, "email": "new@example.com"},
            {
                **data,
                "username": "weak",
                "email": "weak@example.com",
                "password": "123",
            },
        ):
            self.assertEqual(
                self.client.post("/api/users/register/", payload).status_code,
                400,
            )

    def test_jwt_login_refresh_invalid_credentials_and_blocked_user(self):
        self.assertEqual(self.client.get("/api/habits/").status_code, 401)
        payload = {"username": "alice", "password": PASSWORD}
        response = self.client.post("/api/token/", payload)
        self.assertEqual(response.status_code, 200, response.data)
        self.user.refresh_from_db()
        self.assertIsNotNone(self.user.last_login)
        refreshed = self.client.post(
            "/api/token/refresh/", {"refresh": response.data["refresh"]}
        )
        self.assertEqual(refreshed.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {
                refreshed.data['access']}")
        self.assertEqual(self.client.get("/api/habits/").status_code, 200)
        self.client.credentials()
        self.assertEqual(
            self.client.post(
                "/api/token/",
                {
                    **payload,
                    "password": "wrong",
                },
            ).status_code,
            401,
        )
        self.assertEqual(
            self.client.post(
                "/api/token/refresh/", {"refresh": "bad"}
            ).status_code,
            401,
        )
        self.user.is_active = False
        self.user.save()
        self.assertEqual(
            self.client.post("/api/token/", payload).status_code, 401
        )

    def test_profile_chat_link_uniqueness_and_privacy(self):
        self.client.force_authenticate(self.user)
        self.assertEqual(
            self.client.get("/api/users/me/").data["email"], self.user.email
        )
        response = self.client.patch(
            "/api/users/me/", {"telegram_chat_id": 123456}
        )
        self.assertEqual(response.status_code, 200)
        other = User.objects.create_user("other", "other@example.com")
        self.client.force_authenticate(other)
        self.assertEqual(
            self.client.patch(
                "/api/users/me/",
                {
                    "telegram_chat_id": 123456,
                },
            ).status_code,
            400,
        )
        for value in (0, -1):
            self.assertEqual(
                self.client.patch(
                    "/api/users/me/",
                    {
                        "telegram_chat_id": value,
                    },
                ).status_code,
                400,
            )
        self.client.force_authenticate(self.user)
        self.assertEqual(
            self.client.patch(
                "/api/users/me/",
                {
                    "telegram_chat_id": None,
                },
                format="json",
            ).status_code,
            200,
        )
        self.assertEqual(self.client.get("/api/users/1/").status_code, 404)

    @override_settings(CORS_ALLOWED_ORIGINS=["https://frontend.example"])
    def test_cors_preflight_allowed_and_disallowed_origins(self):
        response = self.client.options(
            "/api/habits/",
            HTTP_ORIGIN="https://frontend.example",
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS="authorization,content-type",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["Access-Control-Allow-Origin"], "https://frontend.example"
        )
        denied = self.client.options(
            "/api/habits/",
            HTTP_ORIGIN="https://other.example",
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
        )
        self.assertNotIn("Access-Control-Allow-Origin", denied)

    def test_documentation_and_schema(self):
        for url in ("/api/docs/", "/api/redoc/", "/api/schema/"):
            self.assertEqual(self.client.get(url).status_code, 200)
        schema = SchemaGenerator().get_schema(request=None, public=True)
        validate_schema(schema)
        for path in (
            "/api/users/register/",
            "/api/users/me/",
            "/api/token/",
            "/api/token/refresh/",
            "/api/habits/",
            "/api/habits/{id}/",
            "/api/habits/public/",
        ):
            self.assertIn(path, schema["paths"])
        params = schema["paths"]["/api/habits/"]["get"]["parameters"]
        self.assertEqual(
            {param["name"] for param in params}, {"limit", "offset"}
        )
