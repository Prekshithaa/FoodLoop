import ast
import unittest
from pathlib import Path

import pandas as pd


def load_dashboard_functions():
    source = Path(__file__).parents[1].joinpath('app.py').read_text(encoding='utf-8')
    tree = ast.parse(source)
    required = {
        '_normalize_meal_name',
        'prepare_valid_meal_history',
        'compute_waste_kpis',
        'compute_meal_wise_summary',
    }
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in required]
    namespace = {'pd': pd, 'CANONICAL_MEALS': ['Breakfast', 'Lunch', 'Snacks', 'Dinner']}
    exec(compile(ast.Module(body=functions, type_ignores=[]), '<dashboard functions>', 'exec'), namespace)
    return namespace


class DashboardCalculationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dashboard = load_dashboard_functions()

    def test_aggregates_only_measured_historical_rows(self):
        source = pd.DataFrame([
            {'meal_date': '2026-11-01', 'meal_type': 'Breakfast', 'expected_students': 100, 'actual_students': 90,
             'prepared_kg': 100.0, 'plate_waste_kg': 10.0, 'surplus_kg': 5.0, 'consumed_kg': 85.0},
            {'meal_date': '2026-11-02', 'meal_type': 'Lunch', 'expected_students': 20, 'actual_students': 18,
             'prepared_kg': 10.0, 'plate_waste_kg': 0.0, 'surplus_kg': 2.0, 'consumed_kg': 8.0},
            {'meal_date': 'invalid', 'meal_type': 'Lunch', 'prepared_kg': 50.0},
            {'meal_date': '2026-11-04', 'meal_type': 'Dinner', 'prepared_kg': 0.0},
        ])
        valid, excluded = self.dashboard['prepare_valid_meal_history'](source)
        kpis = self.dashboard['compute_waste_kpis'](valid)
        summary = self.dashboard['compute_meal_wise_summary'](valid).set_index('Meal Type')
        self.assertEqual(excluded, 2)
        self.assertEqual(kpis['records_count'], 2)
        self.assertAlmostEqual(kpis['prepared_kg'], 110.0)
        self.assertAlmostEqual(kpis['total_waste_kg'], 17.0)
        self.assertAlmostEqual(kpis['waste_pct'], 17 / 110 * 100)
        self.assertEqual(summary.loc['Breakfast', 'Waste %'], 15.0)
        self.assertEqual(summary.loc['Lunch', 'Waste %'], 20.0)

    def test_empty_history_has_zero_kpis_and_meal_rows(self):
        kpis = self.dashboard['compute_waste_kpis'](pd.DataFrame())
        summary = self.dashboard['compute_meal_wise_summary'](pd.DataFrame())
        self.assertEqual(kpis['records_count'], 0)
        self.assertEqual(kpis['waste_pct'], 0.0)
        self.assertEqual(len(summary), 4)
        self.assertTrue((summary['Records'] == 0).all())


if __name__ == '__main__':
    unittest.main()
