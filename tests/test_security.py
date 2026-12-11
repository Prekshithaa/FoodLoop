import os
import unittest
import requests
from unittest.mock import Mock, patch

from auth_client import authenticate, get_api_url, logout, register, restore_authentication


API_URL = "https://foodloop-api.example.test"
USER = {"id": "u1", "email": "s@example.org", "role": "STUDENT", "name": "Student"}


class AuthenticationIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"FOODLOOP_API_URL": API_URL})
        self.env.start()

    def tearDown(self):
        self.env.stop()

    @staticmethod
    def response(data=None, *, status=200, ok=True):
        response = Mock(ok=ok, status_code=status)
        response.json.return_value = data or {"success": True, "data": USER}
        return response

    def test_api_url_requires_explicit_config_and_rejects_api_path(self):
        with patch.dict(os.environ, {"FOODLOOP_API_URL": ""}):
            with patch("streamlit.secrets", {}, create=True):
                self.assertIsNone(get_api_url())
        with patch.dict(os.environ, {"FOODLOOP_API_URL": f"{API_URL}/api"}):
            with self.assertRaises(ValueError):
                get_api_url()

    def test_login_uses_api_url_and_strips_email(self):
        session = Mock()
        session.post.return_value = self.response()
        user, error = authenticate(session, "  s@example.org ", "password")
        self.assertIsNone(error)
        self.assertEqual(user["role"], "STUDENT")
        session.post.assert_called_once_with(
            f"{API_URL}/api/auth/login",
            json={"email": "s@example.org", "password": "password"},
            timeout=60,
        )

    def test_registration_maps_each_role_to_backend_route(self):
        session = Mock()
        session.post.return_value = self.response()
        cases = [
            ("STUDENT", "register/student", "fullName"),
            ("FOOD_PROVIDER", "register/provider", "organizationName"),
            ("RECIPIENT_ORGANIZATION", "register/recipient", "organizationName"),
        ]
        for role, route, name_field in cases:
            with self.subTest(role=role):
                user, error = register(session, " Name ", "m@example.org", "long-password", role, {})
                self.assertIsNone(error)
                self.assertEqual(user["role"], "STUDENT")
                call = session.post.call_args
                self.assertEqual(call.args[0], f"{API_URL}/api/auth/{route}")
                self.assertEqual(call.kwargs["json"]["email"], "m@example.org")
                self.assertEqual(call.kwargs["json"][name_field], "Name")

    def test_registration_surfaces_validation_errors(self):
        session = Mock()
        session.post.return_value = self.response(
            {"success": False, "message": "Validation failed", "errors": [{"field": "email", "message": "invalid"}]},
            status=400,
            ok=False,
        )
        user, error = register(session, "Mess", "bad", "short", "FOOD_PROVIDER", {})
        self.assertIsNone(user)
        self.assertEqual(error, "Validation failed: email: invalid")

    def test_connection_error_is_safe_and_clear(self):
        session = Mock()
        session.post.side_effect = requests.ConnectionError()
        user, error = authenticate(session, "s@example.org", "secret-value")
        self.assertIsNone(user)
        self.assertIn("Authentication service is unavailable", error)
        self.assertNotIn("secret-value", error)

    def test_session_restores_user_from_api_cookie_and_logout_clears_it(self):
        session = Mock()
        session.get.return_value = self.response()
        user, error = restore_authentication(session)
        self.assertIsNone(error)
        self.assertEqual(user, USER)
        session.get.assert_called_once_with(f"{API_URL}/api/auth/me", timeout=60)
        logout(session)
        session.post.assert_called_once_with(f"{API_URL}/api/auth/logout", timeout=60)
        session.cookies.clear.assert_called_once()

    def test_missing_api_url_returns_actionable_error_without_network_call(self):
        with patch.dict(os.environ, {"FOODLOOP_API_URL": ""}):
            with patch("streamlit.secrets", {}, create=True):
                session = Mock()
                user, error = authenticate(session, "s@example.org", "password")
                self.assertIsNone(user)
                self.assertIn("Set FOODLOOP_API_URL", error)
                session.post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
