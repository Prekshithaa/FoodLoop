"""Transactional SQLite helpers for FoodLoop redistribution requests."""
import sqlite3
from datetime import datetime


def create_food_request(db_path, listing_id, requested_quantity, message, user):
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        conn.execute("BEGIN IMMEDIATE")
        listing = conn.execute(
            "SELECT quantity FROM food_listings WHERE id = ? AND status = 'Available' AND safety_confirmed = 1",
            (int(listing_id),),
        ).fetchone()
        if not listing or requested_quantity <= 0 or requested_quantity > float(listing[0]):
            raise ValueError("This listing no longer has that quantity available.")
        conn.execute("""
            INSERT INTO food_requests
            (listing_id, recipient_name, recipient_email, requested_quantity, message, status, created_at)
            VALUES (?, ?, ?, ?, ?, 'Pending', ?)
        """, (int(listing_id), user["name"], user["email"], float(requested_quantity),
              message.strip()[:500], datetime.now().isoformat(timespec="seconds")))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def update_food_request_status(db_path, request_id, status, provider_email):
    if status not in ("Accepted", "Rejected"):
        raise ValueError("Unsupported request status.")
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        conn.execute("BEGIN IMMEDIATE")
        request = conn.execute("""
            SELECT r.requested_quantity, r.status, f.id, f.quantity
            FROM food_requests r JOIN food_listings f ON f.id = r.listing_id
            WHERE r.id = ? AND f.provider_email = ?
        """, (int(request_id), provider_email)).fetchone()
        if not request:
            raise ValueError("Request not found for one of your listings.")
        quantity, current_status, listing_id, available = request
        if current_status != "Pending":
            raise ValueError("Only pending requests can be reviewed.")
        if status == "Accepted":
            remaining = float(available) - float(quantity)
            if remaining < -0.00001:
                raise ValueError("Not enough surplus remains for this request.")
            conn.execute("UPDATE food_listings SET quantity = ?, status = ? WHERE id = ? AND provider_email = ?",
                         (max(0.0, remaining), "Available" if remaining > 0.00001 else "Fully Reserved", listing_id, provider_email))
        conn.execute("UPDATE food_requests SET status = ? WHERE id = ?", (status, int(request_id)))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
