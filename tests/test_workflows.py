import sqlite3
import tempfile
import unittest

from workflows import create_food_request, update_food_request_status


class RedistributionWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = self.temp.name + "/workflow.sqlite"
        db = sqlite3.connect(self.db_path)
        db.executescript("""
            CREATE TABLE food_listings (
                id INTEGER PRIMARY KEY, quantity REAL, status TEXT, safety_confirmed INTEGER,
                provider_email TEXT
            );
            CREATE TABLE food_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT, listing_id INTEGER, recipient_name TEXT,
                recipient_email TEXT, requested_quantity REAL, message TEXT, status TEXT, created_at TEXT
            );
            INSERT INTO food_listings VALUES (1, 4.0, 'Available', 1, 'provider@example.org');
            INSERT INTO food_listings VALUES (2, 4.0, 'Available', 1, 'other@example.org');
        """)
        db.commit()
        db.close()

    def tearDown(self):
        self.temp.cleanup()

    def test_request_acceptance_reserves_quantity_for_listing_owner(self):
        create_food_request(self.db_path, 1, 3.0, "  Can collect today  ", {
            "name": "Community Kitchen", "email": "ngo@example.org",
        })
        with self.assertRaisesRegex(ValueError, "one of your listings"):
            update_food_request_status(self.db_path, 1, "Accepted", "other@example.org")
        update_food_request_status(self.db_path, 1, "Accepted", "provider@example.org")
        db = sqlite3.connect(self.db_path)
        self.assertEqual(db.execute("SELECT quantity,status FROM food_listings WHERE id=1").fetchone(), (1.0, "Available"))
        self.assertEqual(db.execute("SELECT status FROM food_requests WHERE id=1").fetchone()[0], "Accepted")
        db.close()
        with self.assertRaisesRegex(ValueError, "Only pending"):
            update_food_request_status(self.db_path, 1, "Accepted", "provider@example.org")

    def test_oversized_request_and_rejected_request_do_not_reserve_food(self):
        with self.assertRaisesRegex(ValueError, "quantity available"):
            create_food_request(self.db_path, 1, 5.0, "", {"name": "NGO", "email": "ngo@example.org"})
        create_food_request(self.db_path, 1, 2.0, "", {"name": "NGO", "email": "ngo@example.org"})
        update_food_request_status(self.db_path, 1, "Rejected", "provider@example.org")
        db = sqlite3.connect(self.db_path)
        self.assertEqual(db.execute("SELECT quantity FROM food_listings WHERE id=1").fetchone()[0], 4.0)
        db.close()


if __name__ == "__main__":
    unittest.main()
