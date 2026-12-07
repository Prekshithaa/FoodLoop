"""
SQLite to PostgreSQL Migration Script for FoodLoop.
Reads existing records from foodloop.db without modifying or deleting the source database,
normalizes them to the PostgreSQL relational schema, and generates SQL migration statements
or inserts them directly into the PostgreSQL database.
"""
import sqlite3
import os
import sys
import json
import argparse
import uuid
from datetime import datetime

SQLITE_DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "foodloop.db"))
OUTPUT_SQL_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "sqlite_migrated_data.sql"))


def read_sqlite_records():
    if not os.path.exists(SQLITE_DB_PATH):
        print(f"Error: Source SQLite database not found at {SQLITE_DB_PATH}")
        sys.exit(1)

    # Open read-only URI
    conn = sqlite3.connect(f"file:{SQLITE_DB_PATH}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    data = {}

    for table in ["feedback", "food_listings", "donation_requests", "food_requests", "waste_records", "meal_history"]:
        try:
            cur.execute(f"SELECT * FROM {table}")
            data[table] = [dict(row) for row in cur.fetchall()]
        except sqlite3.OperationalError:
            data[table] = []

    conn.close()
    return data


def _normalize_user_id(value, argument_name):
    try:
        return str(uuid.UUID(value))
    except (ValueError, AttributeError, TypeError):
        raise ValueError(f"{argument_name} must be an existing PostgreSQL User UUID.")


def generate_postgres_migration(data, provider_user_id, student_user_id, recipient_user_id):
    provider_user_id = _normalize_user_id(provider_user_id, "provider_user_id")
    student_user_id = _normalize_user_id(student_user_id, "student_user_id")
    recipient_user_id = _normalize_user_id(recipient_user_id, "recipient_user_id")

    sql_lines = [
        "-- ============================================================",
        "-- FoodLoop Data Migration from SQLite to PostgreSQL",
        f"-- Generated at: {datetime.now().isoformat()}",
        "-- ============================================================",
        "BEGIN;",
        "",
        "-- Resolve existing accounts; this migration never creates users or profiles.",
        "DO $$ BEGIN",
        f"  IF NOT EXISTS (SELECT 1 FROM \"User\" u JOIN \"ProviderProfile\" p ON p.\"userId\" = u.id WHERE u.id = '{provider_user_id}' AND u.role = 'FOOD_PROVIDER') THEN",
        "    RAISE EXCEPTION 'Provider User ID is missing, has the wrong role, or has no provider profile.';",
        "  END IF;",
        f"  IF NOT EXISTS (SELECT 1 FROM \"User\" u JOIN \"StudentProfile\" p ON p.\"userId\" = u.id WHERE u.id = '{student_user_id}' AND u.role = 'STUDENT') THEN",
        "    RAISE EXCEPTION 'Student User ID is missing, has the wrong role, or has no student profile.';",
        "  END IF;",
        f"  IF NOT EXISTS (SELECT 1 FROM \"User\" u JOIN \"RecipientProfile\" p ON p.\"userId\" = u.id WHERE u.id = '{recipient_user_id}' AND u.role = 'RECIPIENT_ORGANIZATION') THEN",
        "    RAISE EXCEPTION 'Recipient User ID is missing, has the wrong role, or has no recipient profile.';",
        "  END IF;",
        "END $$;",
        "",
    ]

    provider_profile_id = f'(SELECT id FROM "ProviderProfile" WHERE "userId" = \'{provider_user_id}\')'
    student_profile_id = f'(SELECT id FROM "StudentProfile" WHERE "userId" = \'{student_user_id}\')'
    recipient_profile_id = f'(SELECT id FROM "RecipientProfile" WHERE "userId" = \'{recipient_user_id}\')'

    # 1. Migrate meal_history
    meal_history = data.get("meal_history", [])
    if meal_history:
        sql_lines.append("-- Migrate meal_history")
        for m in meal_history:
            meal_date = m.get("meal_date") or datetime.now().strftime("%Y-%m-%d")
            meal_type = (m.get("meal_type") or "LUNCH").upper()
            if meal_type not in ["BREAKFAST", "LUNCH", "SNACKS", "DINNER"]:
                meal_type = "LUNCH"
            menu = (m.get("menu") or "Standard Meal").replace("'", "''")
            expected = int(m.get("expected_students") or 60)
            actual = int(m.get("actual_students") or 55)
            prep_kg = float(m.get("prepared_kg") or 18.0)
            plate_kg = float(m.get("plate_waste_kg") or 1.2)
            surplus_kg = float(m.get("surplus_kg") or 2.0)
            consumed_kg = float(m.get("consumed_kg") or (prep_kg - plate_kg - surplus_kg))
            notes = (m.get("notes") or "").replace("'", "''")

            sql_lines.append(
                f"INSERT INTO \"MealHistory\" (\"providerId\", \"mealDate\", \"mealType\", menu, \"expectedAttendance\", \"actualAttendance\", \"preparedKg\", \"plateWasteKg\", \"surplusKg\", \"consumedKg\", notes, \"createdAt\") "
                f"VALUES ({provider_profile_id}, '{meal_date}', '{meal_type}', '{menu}', {expected}, {actual}, {prep_kg}, {plate_kg}, {surplus_kg}, {consumed_kg}, '{notes}', NOW());"
            )
        sql_lines.append("")

    # 2. Migrate waste_records
    waste_records = data.get("waste_records", [])
    if waste_records:
        sql_lines.append("-- Migrate waste_records")
        for w in waste_records:
            w_type_raw = str(w.get("waste_type") or "Plate Waste").strip().upper()
            waste_type = "PLATE_WASTE" if "PLATE" in w_type_raw else "UNSERVED_SURPLUS"
            meal_type = (w.get("meal_type") or "LUNCH").upper()
            if meal_type not in ["BREAKFAST", "LUNCH", "SNACKS", "DINNER"]:
                meal_type = "LUNCH"
            qty_kg = float(w.get("quantity_kg") or 1.0)
            rec_date = w.get("record_date") or datetime.now().strftime("%Y-%m-%d")
            notes = (w.get("notes") or "").replace("'", "''")

            sql_lines.append(
                f"INSERT INTO \"WasteRecord\" (\"providerId\", \"wasteType\", \"mealType\", \"quantityKg\", \"recordDate\", notes, \"createdAt\") "
                f"VALUES ({provider_profile_id}, '{waste_type}', '{meal_type}', {qty_kg}, '{rec_date}', '{notes}', NOW());"
            )
        sql_lines.append("")

    # 3. Migrate feedback
    feedback_rows = data.get("feedback", [])
    if feedback_rows:
        sql_lines.append("-- Migrate feedback")
        for fb in feedback_rows:
            meal_type = (fb.get("meal_type") or "BREAKFAST").upper()
            if meal_type not in ["BREAKFAST", "LUNCH", "SNACKS", "DINNER"]:
                meal_type = "BREAKFAST"
            rating = int(fb.get("rating") or 4)
            portion_raw = str(fb.get("portion") or fb.get("portion_size") or "Just right").lower()
            if "little" in portion_raw or "small" in portion_raw:
                portion = "TOO_LITTLE"
            elif "much" in portion_raw or "large" in portion_raw:
                portion = "TOO_MUCH"
            else:
                portion = "JUST_RIGHT"

            waste_obs_raw = str(fb.get("waste_observation") or "No").lower()
            if "lot" in waste_obs_raw:
                waste_obs = "A_LOT"
            elif "little" in waste_obs_raw or "yes" in waste_obs_raw:
                waste_obs = "LITTLE"
            elif "not sure" in waste_obs_raw:
                waste_obs = "NOT_SURE"
            else:
                waste_obs = "NONE"

            suggestion = (fb.get("suggestion") or "").replace("'", "''")
            created_at = fb.get("submitted_at") or fb.get("created_at") or datetime.now().isoformat()

            sql_lines.append(
                f"INSERT INTO \"MealFeedback\" (\"studentId\", \"providerId\", \"mealType\", \"dishName\", rating, \"tasteRating\", \"portionSize\", \"wasteObservation\", suggestion, \"createdAt\") "
                f"VALUES ({student_profile_id}, {provider_profile_id}, '{meal_type}', 'Daily Meal', {rating}, {rating}, '{portion}', '{waste_obs}', '{suggestion}', '{created_at}');"
            )
        sql_lines.append("")

    # 4. Migrate food_listings & requests
    listings = data.get("food_listings", [])
    if listings:
        sql_lines.append("-- Migrate food_listings and requests")
        for idx, item in enumerate(listings):
            listing_id = f"listing-legacy-{item.get('id') or idx + 1}"
            food_name = (item.get("food_name") or "Cooked Meal").replace("'", "''")
            category = (item.get("category") or "Rice and grains").replace("'", "''")
            quantity = float(item.get("quantity") or 3.0)
            unit = (item.get("unit") or "kg").replace("'", "''")
            prep_time = item.get("preparation_time") or item.get("prepared_at") or "12:30 PM"
            deadline = item.get("pickup_deadline") or "03:00 PM"
            location = (item.get("location") or "Bengaluru").replace("'", "''")
            desc = (item.get("description") or "").replace("'", "''")
            status = "AVAILABLE" if (item.get("status") or "").lower() == "available" else "ACCEPTED"

            sql_lines.append(
                f"INSERT INTO \"SurplusFood\" (id, \"providerId\", \"foodName\", category, \"quantityAvailable\", \"totalQuantity\", unit, \"preparationTime\", \"collectionDeadline\", \"pickupAddress\", \"storageInstructions\", \"safetyConfirmed\", status, \"createdAt\", \"updatedAt\") "
                f"VALUES ('{listing_id}', {provider_profile_id}, '{food_name}', '{category}', {quantity}, {quantity}, '{unit}', '{prep_time}', '{deadline}', '{location}', '{desc}', true, '{status}', NOW(), NOW());"
            )

            # Check requests
            requests = [r for r in data.get("food_requests", []) if r.get("listing_id") == item.get("id")]
            if not requests and data.get("donation_requests"):
                requests = [r for r in data.get("donation_requests", []) if r.get("listing_id") == item.get("id")]

            for req_idx, req in enumerate(requests):
                req_id = f"req-legacy-{listing_id}-{req_idx + 1}"
                req_qty = float(req.get("requested_quantity") or quantity)
                req_msg = (req.get("message") or "Collection requested via FoodLoop").replace("'", "''")
                req_status = "ACCEPTED" if (req.get("status") or "").lower() == "accepted" else "PENDING"

                sql_lines.append(
                    f"INSERT INTO \"FoodRequest\" (id, \"surplusFoodId\", \"recipientId\", \"requestedQuantity\", message, status, \"createdAt\", \"updatedAt\") "
                    f"VALUES ('{req_id}', '{listing_id}', {recipient_profile_id}, {req_qty}, '{req_msg}', '{req_status}', NOW(), NOW());"
                )
        sql_lines.append("")

    sql_lines.append("COMMIT;")
    return "\n".join(sql_lines)


def main():
    print("=== FoodLoop SQLite to PostgreSQL Migration Utility ===")
    parser = argparse.ArgumentParser(description="Generate PostgreSQL SQL for the local SQLite records.")
    parser.add_argument("--provider-user-id", required=True, help="Existing PostgreSQL User UUID with a FOOD_PROVIDER profile")
    parser.add_argument("--student-user-id", required=True, help="Existing PostgreSQL User UUID with a STUDENT profile")
    parser.add_argument("--recipient-user-id", required=True, help="Existing PostgreSQL User UUID with a RECIPIENT_ORGANIZATION profile")
    args = parser.parse_args()
    try:
        ids = (
            _normalize_user_id(args.provider_user_id, "--provider-user-id"),
            _normalize_user_id(args.student_user_id, "--student-user-id"),
            _normalize_user_id(args.recipient_user_id, "--recipient-user-id"),
        )
    except ValueError as exc:
        parser.error(str(exc))

    print(f"Reading from: {SQLITE_DB_PATH}")
    data = read_sqlite_records()

    total_records = sum(len(v) for v in data.values())
    print(f"Found {total_records} records across {len(data)} tables:")
    for t, rows in data.items():
        print(f"  - {t}: {len(rows)} record(s)")

    sql_content = generate_postgres_migration(data, *ids)
    with open(OUTPUT_SQL_PATH, "w", encoding="utf-8") as f:
        f.write(sql_content)

    print(f"\nMigration SQL script generated at: {OUTPUT_SQL_PATH}")
    print("Source SQLite database was kept completely intact and unmodified.")


if __name__ == "__main__":
    main()
