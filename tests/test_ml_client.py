import ast
import os
import unittest
from types import SimpleNamespace
from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch

import requests


def load_ml_client_functions():
    source = Path(__file__).parents[1].joinpath('app.py').read_text(encoding='utf-8')
    tree = ast.parse(source)
    names = {'streamlit_setting', 'build_ml_history_payload', 'request_ml_prediction'}
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    namespace = {
        'pd': __import__('pandas'),
        'date': date,
        'requests': requests,
        'os': os,
        'st': SimpleNamespace(secrets={}),
        'ML_SERVICE_URL': 'http://ml.test',
    }
    exec(compile(ast.Module(body=functions, type_ignores=[]), '<ML client functions>', 'exec'), namespace)
    return namespace


class MLClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = load_ml_client_functions()

    def test_prediction_request_returns_service_label_and_actual_history(self):
        response = Mock(status_code=200)
        response.json.return_value = {'mode': 'STATISTICAL_BASELINE', 'is_trained_model': False}
        with patch.object(requests, 'post', return_value=response) as post:
            prediction, error = self.client['request_ml_prediction'](30, 'Lunch', 1)
        self.assertIsNone(error)
        self.assertEqual(prediction['mode'], 'STATISTICAL_BASELINE')
        self.assertEqual(post.call_args.kwargs['json']['expectedStudents'], 30)
        self.assertEqual(post.call_args.kwargs['json']['historicalRecords'], [])

    def test_prediction_forwards_configured_service_key(self):
        response = Mock(status_code=200)
        response.json.return_value = {'mode': 'STATISTICAL_BASELINE'}
        with patch.dict(os.environ, {'ML_SERVICE_API_KEY': 'test-only-key'}):
            with patch.object(requests, 'post', return_value=response) as post:
                prediction, error = self.client['request_ml_prediction'](30, 'Lunch', 1)
        self.assertIsNone(error)
        self.assertIsNotNone(prediction)
        self.assertEqual(post.call_args.kwargs['headers']['X-FoodLoop-Service-Key'], 'test-only-key')

    def test_offline_service_returns_clear_fallback_error(self):
        with patch.object(requests, 'post', side_effect=requests.ConnectionError()):
            prediction, error = self.client['request_ml_prediction'](30, 'Lunch', 1)
        self.assertIsNone(prediction)
        self.assertEqual(error, 'Unable to reach ML service (ConnectionError)')


if __name__ == '__main__':
    unittest.main()
