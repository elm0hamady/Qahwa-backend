from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import override_settings
from kombu.exceptions import OperationalError
from rest_framework import status
from rest_framework.test import APITestCase


@override_settings(
    FRONTEND_URL="http://localhost:5173",
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
)
class RegistrationTests(APITestCase):
    credentials = {
        "first_name": "Quiz",
        "last_name": "Host",
        "username": "quiz-host",
        "email": "quiz-host@example.invalid",
        "password": "test-only-unique-passphrase-784",
        "password_confirm": "test-only-unique-passphrase-784",
    }

    @patch("apps.accounts.views.send_user_confirmation_email.delay")
    def test_registration_requires_email_verification(self, deliver_email):
        response = self.client.post("/api/register/", self.credentials, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        host = get_user_model().objects.get(username=self.credentials["username"])
        self.assertFalse(host.is_active)
        deliver_email.assert_called_once()
        username, email, link = deliver_email.call_args.args
        self.assertEqual((username, email), (host.username, host.email))
        self.assertTrue(link.startswith("http://localhost:5173/verify-email/"))
        uid, token = link.rsplit("/", 2)[-2:]

        response = self.client.get(f"/api/verify-email/{uid}/{token}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        host.refresh_from_db()
        self.assertTrue(host.is_active)

    @patch(
        "apps.accounts.views.send_user_confirmation_email.delay",
        side_effect=OperationalError("broker unavailable"),
    )
    def test_broker_failure_rolls_back_registration(self, deliver_email):
        response = self.client.post("/api/register/", self.credentials, format="json")

        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        deliver_email.assert_called_once()
        self.assertFalse(
            get_user_model()
            .objects.filter(username=self.credentials["username"])
            .exists()
        )
