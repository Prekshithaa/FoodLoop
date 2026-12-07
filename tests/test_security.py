import unittest
import requests
from unittest.mock import Mock

from auth_client import authenticate, register


class AuthenticationSecurityTests(unittest.TestCase):
    def test_login_uses_existing_api_cookie_session(self):
        session = Mock()
        response = Mock(ok=True)
        response.json.return_value = {'success': True, 'data': {'id': 'u1', 'email': 's@example.org', 'role': 'STUDENT', 'name': 'Student'}}
        session.post.return_value = response
        user, error = authenticate(session, '  s@example.org ', 'password')
        self.assertIsNone(error)
        self.assertEqual(user['role'], 'STUDENT')
        session.post.assert_called_once()
        self.assertEqual(session.post.call_args.kwargs['json']['email'], 's@example.org')

    def test_registration_maps_role_to_existing_backend_route(self):
        session = Mock()
        response = Mock(ok=True)
        response.json.return_value = {'success': True, 'data': {'role': 'FOOD_PROVIDER'}}
        session.post.return_value = response
        user, error = register(session, 'Mess', 'm@example.org', 'long-password', 'FOOD_PROVIDER', {
            'organizationType': 'College Mess', 'address': 'Campus', 'contactNumber': '1234567890',
        })
        self.assertIsNone(error)
        self.assertEqual(user['role'], 'FOOD_PROVIDER')
        self.assertTrue(session.post.call_args.args[0].endswith('/api/auth/register/provider'))

    def test_auth_service_failure_is_safe_and_clear(self):
        session = Mock()
        session.post.side_effect = requests.ConnectionError()
        user, error = authenticate(session, 's@example.org', 'secret-value')
        self.assertIsNone(user)
        self.assertIn('Authentication service is unavailable', error)
        self.assertNotIn('secret-value', error)


if __name__ == "__main__":
    unittest.main()
