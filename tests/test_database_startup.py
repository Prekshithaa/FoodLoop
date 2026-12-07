import ast
import sqlite3
import tempfile
import unittest
from pathlib import Path


def load_database_initializer(db_path):
    source = Path(__file__).parents[1].joinpath('app.py').read_text(encoding='utf-8')
    tree = ast.parse(source)
    names = {'get_connection', 'get_columns', 'ensure_columns', 'init_database'}
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    namespace = {'sqlite3': sqlite3, 'DB_PATH': Path(db_path)}
    exec(compile(ast.Module(body=functions, type_ignores=[]), '<database initializer>', 'exec'), namespace)
    return namespace['init_database']


class DatabaseStartupTests(unittest.TestCase):
    def test_startup_adds_columns_without_changing_rows_or_seeding_samples(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'legacy.sqlite'
            db = sqlite3.connect(path)
            db.executescript("""
                CREATE TABLE feedback (id INTEGER PRIMARY KEY, student_name TEXT, portion TEXT, submitted_at TEXT);
                CREATE TABLE food_listings (id INTEGER PRIMARY KEY, prepared_at TEXT, quantity REAL);
                CREATE TABLE food_requests (id INTEGER PRIMARY KEY, listing_id INTEGER, status TEXT);
                CREATE TABLE donation_requests (id INTEGER PRIMARY KEY, organization_name TEXT);
                CREATE TABLE waste_records (id INTEGER PRIMARY KEY, quantity_kg REAL);
                CREATE TABLE meal_history (id INTEGER PRIMARY KEY, meal_date TEXT, prepared_kg REAL);
                INSERT INTO feedback VALUES (1, 'Old student', 'Just right', '2026-10-01');
                INSERT INTO food_listings VALUES (1, '12:30 PM', 5.0);
                INSERT INTO donation_requests VALUES (1, 'Old NGO');
                INSERT INTO waste_records VALUES (1, 2.5);
                INSERT INTO meal_history VALUES (1, '2026-10-01', 50.0);
            """)
            db.commit()
            db.close()

            initialize = load_database_initializer(path)
            initialize()
            initialize()
            db = sqlite3.connect(path)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM feedback').fetchone()[0], 1)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM food_listings').fetchone()[0], 1)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM donation_requests').fetchone()[0], 1)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM waste_records').fetchone()[0], 1)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM meal_history').fetchone()[0], 1)
            self.assertEqual(db.execute('SELECT preparation_time FROM food_listings WHERE id=1').fetchone()[0], '12:30 PM')
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            db.close()


if __name__ == '__main__':
    unittest.main()
