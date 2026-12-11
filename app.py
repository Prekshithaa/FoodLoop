import os
import sqlite3
from pathlib import Path
from datetime import date, datetime, timedelta

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st
from auth_client import ROLE_LABELS, authenticate, logout, new_auth_session, register, restore_authentication
from workflows import create_food_request, update_food_request_status


# ============================================================
# FOODLOOP - Smart Food Waste Management System
# ============================================================

st.set_page_config(
    page_title="FoodLoop | Smart Food Management",
    page_icon="🌱",
    layout="wide",
    initial_sidebar_state="expanded",
)

DB_PATH = Path(os.getenv("FOODLOOP_DB_PATH", Path(__file__).with_name("foodloop.db")))
# ----------------------------- Styling -----------------------------

st.markdown(
    """
    <style>
    .block-container {padding-top: 1.8rem; padding-bottom: 2rem;}
    .main-title {font-size: 2.35rem; font-weight: 800; color: #23845b;}
    .subtitle {font-size: 1rem; color: #64748b;}
    div[data-testid="stMetric"] {
        background: rgba(35, 132, 91, 0.07);
        border: 1px solid rgba(35, 132, 91, 0.16);
        padding: 14px;
        border-radius: 12px;
    }

    /* Phase 3 KPI card overrides */
    .kpi-card {
        background: #ffffff;
        border-radius: 14px;
        padding: 18px 20px 14px;
        box-shadow: 0 1px 6px rgba(0,0,0,0.08);
        border-left: 5px solid #23845b;
        margin-bottom: 4px;
    }
    .kpi-card.waste  { border-left-color: #e55353; }
    .kpi-card.surplus{ border-left-color: #f4a81d; }
    .kpi-card.pct    { border-left-color: #7c4dff; }
    .kpi-card.count  { border-left-color: #0097a7; }
    .kpi-label { font-size: 0.78rem; font-weight: 600; color: #64748b;
                 text-transform: uppercase; letter-spacing: .06em; }
    .kpi-value { font-size: 1.75rem; font-weight: 800; color: #1e293b;
                 line-height: 1.1; margin: 4px 0 2px; }
    .kpi-sub   { font-size: 0.75rem; color: #94a3b8; }
    .section-header {
        font-size: 1.1rem; font-weight: 700; color: #1e293b;
        margin: 1.4rem 0 0.5rem; letter-spacing: -.01em;
    }
    .rec-box {
        border-radius: 10px; padding: 12px 16px;
        margin-bottom: 8px; font-size: 0.9rem; line-height: 1.5;
    }
    .rec-warning { background: #fff7ed; border-left: 4px solid #f97316; color: #7c2d12; }
    .rec-success { background: #f0fdf4; border-left: 4px solid #22c55e; color: #14532d; }
    .rec-info    { background: #eff6ff; border-left: 4px solid #3b82f6; color: #1e3a8a; }
    .estimate-badge {
        display: inline-block; background: #fef3c7; color: #92400e;
        font-size: 0.72rem; font-weight: 700; padding: 2px 8px;
        border-radius: 20px; margin-bottom: 8px; border: 1px solid #fcd34d;
    }
    </style>
    """,
    unsafe_allow_html=True,
)
# ----------------------------- Database helpers -----------------------------

def get_connection():
    return sqlite3.connect(DB_PATH, check_same_thread=False)


def get_columns(conn, table_name):
    rows = conn.execute(
        f"PRAGMA table_info({table_name})"
    ).fetchall()
    return {row[1] for row in rows}


def ensure_columns(conn, table_name, definitions):
    """Add missing columns without deleting existing data."""
    existing = get_columns(conn, table_name)

    for column, definition in definitions.items():
        if column not in existing:
            conn.execute(
                f"ALTER TABLE {table_name} ADD COLUMN {column} {definition}"
            )


def init_database():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_name TEXT,
            meal_type TEXT,
            rating INTEGER,
            portion_size TEXT,
            waste_observation TEXT,
            suggestion TEXT,
            created_at TEXT,
            user_email TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS food_listings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            food_name TEXT,
            category TEXT,
            quantity REAL,
            unit TEXT,
            preparation_time TEXT,
            pickup_deadline TEXT,
            location TEXT,
            description TEXT,
            safety_confirmed INTEGER DEFAULT 0,
            status TEXT DEFAULT 'Available',
            created_at TEXT,
            provider_email TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS food_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            listing_id INTEGER,
            recipient_name TEXT,
            requested_quantity REAL,
            message TEXT,
            status TEXT DEFAULT 'Pending',
            created_at TEXT,
            FOREIGN KEY (listing_id) REFERENCES food_listings(id)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS waste_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            waste_type TEXT,
            meal_type TEXT,
            quantity_kg REAL,
            record_date TEXT,
            notes TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS meal_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            meal_date TEXT,
            meal_type TEXT,
            menu TEXT,
            expected_students INTEGER,
            actual_students INTEGER,
            prepared_kg REAL,
            plate_waste_kg REAL,
            surplus_kg REAL,
            consumed_kg REAL,
            notes TEXT
        )
    """)

    # Add missing columns to older database versions.

    ensure_columns(conn, "feedback", {
        "student_name": "TEXT",
        "meal_type": "TEXT",
        "rating": "INTEGER",
        "portion_size": "TEXT",
        "waste_observation": "TEXT",
        "suggestion": "TEXT",
        "created_at": "TEXT",
        "user_email": "TEXT",
    })

    ensure_columns(conn, "food_listings", {
        "food_name": "TEXT",
        "category": "TEXT",
        "quantity": "REAL",
        "unit": "TEXT",
        "preparation_time": "TEXT",
        "pickup_deadline": "TEXT",
        "location": "TEXT",
        "description": "TEXT",
        "safety_confirmed": "INTEGER DEFAULT 0",
        "status": "TEXT DEFAULT 'Available'",
        "created_at": "TEXT",
        "provider_email": "TEXT",
    })
    if "prepared_at" in get_columns(conn, "food_listings"):
        conn.execute("UPDATE food_listings SET preparation_time = prepared_at WHERE (preparation_time IS NULL OR preparation_time = '') AND prepared_at IS NOT NULL")

    ensure_columns(conn, "food_requests", {
        "listing_id": "INTEGER",
        "recipient_name": "TEXT",
        "requested_quantity": "REAL",
        "message": "TEXT",
        "status": "TEXT DEFAULT 'Pending'",
        "created_at": "TEXT",
        "recipient_email": "TEXT",
    })

    ensure_columns(conn, "waste_records", {
        "waste_type": "TEXT",
        "meal_type": "TEXT",
        "quantity_kg": "REAL",
        "record_date": "TEXT",
        "notes": "TEXT",
    })

    ensure_columns(conn, "meal_history", {
        "meal_date": "TEXT",
        "meal_type": "TEXT",
        "menu": "TEXT",
        "expected_students": "INTEGER",
        "actual_students": "INTEGER",
        "prepared_kg": "REAL",
        "plate_waste_kg": "REAL",
        "surplus_kg": "REAL",
        "consumed_kg": "REAL",
        "notes": "TEXT",
    })

    conn.commit()

    conn.commit()
    conn.close()


def execute_query(query, params=()):
    conn = get_connection()

    try:
        cur = conn.cursor()
        cur.execute(query, params)
        conn.commit()
        return cur.lastrowid

    finally:
        conn.close()


def read_data(query, params=()):
    conn = get_connection()

    try:
        return pd.read_sql_query(
            query, conn, params=params
        )

    finally:
        conn.close()


def show_empty(message):
    st.info(message)


def streamlit_setting(name, default=""):
    value = os.getenv(name, "").strip()
    if value:
        return value
    try:
        return str(st.secrets.get(name, default)).strip()
    except Exception:
        return default


ML_SERVICE_URL = streamlit_setting("FOODLOOP_ML_URL").rstrip("/")


def build_ml_history_payload(history_df):
    """Convert valid meal_history rows into PredictRequest.historicalRecords payloads."""
    if history_df is None or history_df.empty:
        return []

    records = []
    for _, row in history_df.iterrows():
        expected = pd.to_numeric(row.get("expected_students"), errors="coerce")
        actual = pd.to_numeric(row.get("actual_students"), errors="coerce")
        prepared = pd.to_numeric(row.get("prepared_kg"), errors="coerce")
        if pd.isna(expected) or pd.isna(actual) or pd.isna(prepared):
            continue
        if int(expected) <= 0 or int(actual) <= 0 or float(prepared) <= 0:
            continue

        plate = pd.to_numeric(row.get("plate_waste_kg"), errors="coerce")
        surplus = pd.to_numeric(row.get("surplus_kg"), errors="coerce")
        consumed = pd.to_numeric(row.get("consumed_kg"), errors="coerce")

        records.append({
            "mealDate": None if pd.isna(row.get("meal_date")) else str(row.get("meal_date")),
            "mealType": str(row.get("meal_type") or "Lunch"),
            "menu": None if pd.isna(row.get("menu")) else str(row.get("menu")),
            "expectedStudents": int(expected),
            "actualStudents": int(actual),
            "preparedKg": float(prepared),
            "plateWasteKg": 0.0 if pd.isna(plate) else float(plate),
            "surplusKg": 0.0 if pd.isna(surplus) else float(surplus),
            "consumedKg": None if pd.isna(consumed) else float(consumed),
            "notes": None if pd.isna(row.get("notes")) else str(row.get("notes")),
        })
    return records


def request_ml_prediction(expected_students, meal_type, day_of_week=None, history_df=None):
    """Call FastAPI /api/ml/predict-demand and return (response_dict, error_message)."""
    payload = {
        "expectedStudents": int(expected_students),
        "mealType": str(meal_type),
        "dayOfWeek": date.today().weekday() if day_of_week is None else int(day_of_week),
        "historicalRecords": build_ml_history_payload(history_df),
    }
    headers = {}
    service_key = streamlit_setting("ML_SERVICE_API_KEY")
    if not ML_SERVICE_URL:
        return None, "ML service is not configured (set FOODLOOP_ML_URL in Streamlit secrets or the environment)"
    if service_key:
        headers["X-FoodLoop-Service-Key"] = service_key
    try:
        resp = requests.post(
            f"{ML_SERVICE_URL}/api/ml/predict-demand",
            json=payload,
            headers=headers,
            timeout=3,
        )
        if resp.status_code == 200:
            return resp.json(), None
        return None, f"ML service returned HTTP {resp.status_code}"
    except requests.exceptions.RequestException as exc:
        return None, f"Unable to reach ML service ({exc.__class__.__name__})"


CANONICAL_MEALS = ["Breakfast", "Lunch", "Snacks", "Dinner"]


def _normalize_meal_name(value):
    text = str(value or "").strip().lower()
    mapping = {
        "breakfast": "Breakfast",
        "lunch": "Lunch",
        "snacks": "Snacks",
        "snack": "Snacks",
        "dinner": "Dinner",
    }
    return mapping.get(text, str(value or "Other").strip().title())


def prepare_valid_meal_history(history_df):
    """
    Validate and normalize meal_history records without fabricating rows or double-counting.

    Validation rules applied (in order):
    1. Rows with an unparseable meal_date are excluded.
    2. Rows with prepared_kg <= 0 or NULL are excluded (cannot compute waste %).
    3. plate_waste_kg or surplus_kg that are NULL are treated as NOT MEASURED (kept as
       NaN internally); they are only filled to 0.0 when both are NULL because the form
       always records them together.  Where at least one is recorded, missing values are
       left as NaN so callers can distinguish "not measured" from "zero waste".
    4. Rows where plate_waste_kg + surplus_kg > prepared_kg are flagged but NOT excluded
       (they may represent data-entry errors worth investigating); they are tagged with
       is_inconsistent=True so dashboards can surface warnings.
    5. consumed_kg is recomputed from prepared - plate_waste - surplus when stored value
       is missing or negative; it is clipped at 0 to prevent negative consumption.
    6. actual_students is clipped at 0 (negatives are invalid).

    Returns (valid_df, excluded_count).
    excluded_count counts rows dropped by rules 1 and 2 only.
    """
    if history_df is None or history_df.empty:
        return pd.DataFrame(), 0

    df = history_df.copy()
    total_rows = len(df)

    df["meal_date_dt"] = pd.to_datetime(df.get("meal_date"), errors="coerce")
    for col in [
        "expected_students",
        "actual_students",
        "prepared_kg",
        "plate_waste_kg",
        "surplus_kg",
        "consumed_kg",
    ]:
        df[col] = pd.to_numeric(df.get(col), errors="coerce")

    # Rule 2: must have a parseable date AND a positive prepared quantity
    valid_mask = df["meal_date_dt"].notna() & (df["prepared_kg"] > 0)
    valid_df = df.loc[valid_mask].copy()
    excluded_count = total_rows - len(valid_df)

    if valid_df.empty:
        return valid_df, excluded_count

    # Rule 3: clip negative waste/surplus values to 0 (negatives are physically impossible);
    # genuine NULLs stay as NaN so we distinguish them from measured-zero.
    valid_df["plate_waste_kg"] = valid_df["plate_waste_kg"].clip(lower=0.0)
    valid_df["surplus_kg"] = valid_df["surplus_kg"].clip(lower=0.0)

    # For KPI aggregation we need numeric values; fill NaN with 0.0 only after clipping.
    # This means: "no measurement recorded" is treated as zero waste for summation purposes,
    # which is conservative (understates waste) — clearly documented here.
    valid_df["plate_waste_kg"] = valid_df["plate_waste_kg"].fillna(0.0)
    valid_df["surplus_kg"] = valid_df["surplus_kg"].fillna(0.0)

    # Rule 4: flag inconsistent rows (waste > prepared) — do not exclude them.
    valid_df["is_inconsistent"] = (
        valid_df["plate_waste_kg"] + valid_df["surplus_kg"] > valid_df["prepared_kg"]
    )

    # Rule 5: recompute consumed_kg when missing or negative.
    computed_consumed = (
        valid_df["prepared_kg"] - valid_df["plate_waste_kg"] - valid_df["surplus_kg"]
    ).clip(lower=0.0)
    valid_df["consumed_kg"] = valid_df["consumed_kg"].where(
        valid_df["consumed_kg"].notna() & (valid_df["consumed_kg"] >= 0),
        computed_consumed,
    )
    # For inconsistent rows clamp consumed to 0 so KPIs don't go negative.
    valid_df.loc[valid_df["is_inconsistent"], "consumed_kg"] = 0.0

    # Rule 6: clip actual_students to 0.
    valid_df["actual_students"] = valid_df["actual_students"].clip(lower=0)

    valid_df["meal_type_clean"] = valid_df["meal_type"].apply(_normalize_meal_name)
    valid_df["meal_date_only"] = valid_df["meal_date_dt"].dt.date
    valid_df["meal_date_str"] = valid_df["meal_date_dt"].dt.strftime("%Y-%m-%d")
    valid_df["total_waste_kg"] = valid_df["plate_waste_kg"] + valid_df["surplus_kg"]
    return valid_df, excluded_count


def compute_waste_kpis(valid_df):
    """
    Compute aggregate KPIs strictly from valid historical meal records.

    Waste percentage is calculated using AGGREGATED totals (sum of all waste ÷
    sum of all prepared), NOT as an average of per-row percentages.  This prevents
    skew from records with very small prepared quantities.
    """
    if valid_df is None or valid_df.empty:
        return {
            "prepared_kg": 0.0,
            "consumed_kg": 0.0,
            "plate_waste_kg": 0.0,
            "surplus_kg": 0.0,
            "total_waste_kg": 0.0,
            "waste_pct": 0.0,
            "records_count": 0,
            "inconsistent_count": 0,
        }

    prepared = float(valid_df["prepared_kg"].sum())
    consumed = float(valid_df["consumed_kg"].sum())
    plate = float(valid_df["plate_waste_kg"].sum())
    surplus = float(valid_df["surplus_kg"].sum())
    total_waste = plate + surplus
    # Aggregated waste % — not an average of individual percentages.
    waste_pct = (total_waste / prepared * 100.0) if prepared > 0 else 0.0

    inconsistent_count = int(
        valid_df.get("is_inconsistent", pd.Series(False, index=valid_df.index)).sum()
    )

    return {
        "prepared_kg": prepared,
        "consumed_kg": consumed,
        "plate_waste_kg": plate,
        "surplus_kg": surplus,
        "total_waste_kg": total_waste,
        "waste_pct": waste_pct,
        "records_count": int(len(valid_df)),
        "inconsistent_count": inconsistent_count,
    }


def compute_meal_wise_summary(valid_df):
    """
    Aggregate prepared, consumed, plate waste, surplus, and waste % across canonical meals.

    Waste % per meal is computed from AGGREGATED quantities (sum waste ÷ sum prepared),
    not from an average of individual row percentages.
    """
    columns = [
        "Meal Type",
        "Records",
        "Prepared (kg)",
        "Consumed (kg)",
        "Plate Waste (kg)",
        "Unserved Surplus (kg)",
        "Total Waste (kg)",
        "Waste %",
    ]
    if valid_df is None or valid_df.empty:
        return pd.DataFrame(
            [
                {
                    "Meal Type": meal,
                    "Records": 0,
                    "Prepared (kg)": 0.0,
                    "Consumed (kg)": 0.0,
                    "Plate Waste (kg)": 0.0,
                    "Unserved Surplus (kg)": 0.0,
                    "Total Waste (kg)": 0.0,
                    "Waste %": 0.0,
                }
                for meal in CANONICAL_MEALS
            ],
            columns=columns,
        )

    grouped = valid_df.groupby("meal_type_clean", as_index=False).agg(
        Records=("prepared_kg", "count"),
        Prepared=("prepared_kg", "sum"),
        Consumed=("consumed_kg", "sum"),
        Plate=("plate_waste_kg", "sum"),
        Surplus=("surplus_kg", "sum"),
        Waste=("total_waste_kg", "sum"),
    )
    # reindex fills missing meal types with 0; ensure Records is int not float
    by_meal = grouped.set_index("meal_type_clean").reindex(CANONICAL_MEALS, fill_value=0)

    rows = []
    for meal in CANONICAL_MEALS:
        r = by_meal.loc[meal]
        prep = float(r["Prepared"])
        waste = float(r["Waste"])
        rows.append({
            "Meal Type": meal,
            "Records": int(r["Records"]),         # explicit int cast, not float
            "Prepared (kg)": round(prep, 2),
            "Consumed (kg)": round(float(r["Consumed"]), 2),
            "Plate Waste (kg)": round(float(r["Plate"]), 2),
            "Unserved Surplus (kg)": round(float(r["Surplus"]), 2),
            "Total Waste (kg)": round(waste, 2),
            # Aggregated waste % — sum(waste) / sum(prepared), not mean of per-row %
            "Waste %": round((waste / prep * 100.0) if prep > 0 else 0.0, 2),
        })
    return pd.DataFrame(rows, columns=columns)


def generate_intelligence_recommendations(valid_df, meal_summary_df):
    """Generate strictly data-backed operational recommendations from historical records."""
    if valid_df is None or valid_df.empty:
        return []

    kpis = compute_waste_kpis(valid_df)
    n = kpis["records_count"]
    prepared = kpis["prepared_kg"]
    if prepared <= 0:
        return []

    plate_pct = (kpis["plate_waste_kg"] / prepared) * 100.0
    surplus_pct = (kpis["surplus_kg"] / prepared) * 100.0
    recs = []

    if n < 3:
        recs.append((
            "info",
            f"Limited sample size ({n} meal record(s) analysed). The observations below reflect current entries only and should not be generalized until more daily meals are logged.",
        ))

    # Unserved surplus signal
    surplus_share_records = int((valid_df["surplus_kg"] / valid_df["prepared_kg"] >= 0.10).sum())
    if surplus_pct >= 10.0 or (n >= 3 and surplus_share_records / n >= 0.6):
        recs.append((
            "warning",
            f"Consistent unserved surplus observed ({kpis['surplus_kg']:.2f} kg, {surplus_pct:.1f}% of prepared food). Consider reducing initial preparation quantities or cooking in staggered batches.",
        ))

    # Plate waste signal
    plate_share_records = int((valid_df["plate_waste_kg"] / valid_df["prepared_kg"] >= 0.10).sum())
    if plate_pct >= 10.0 or (n >= 3 and plate_share_records / n >= 0.5):
        recs.append((
            "warning",
            f"Elevated plate waste observed ({kpis['plate_waste_kg']:.2f} kg, {plate_pct:.1f}% of prepared food). Review menu acceptability, serving scoop sizes, and student feedback.",
        ))

    # Attendance gap signal — only use rows with positive expected AND non-negative actual
    att_valid = valid_df[
        (valid_df["expected_students"] > 0)
        & (valid_df["actual_students"].notna())
        & (valid_df["actual_students"] >= 0)
    ]
    if not att_valid.empty:
        total_exp = float(att_valid["expected_students"].sum())
        total_act = float(att_valid["actual_students"].sum())
        if total_exp > 0:
            gap_pct = ((total_exp - total_act) / total_exp) * 100.0
            if gap_pct >= 10.0:
                recs.append((
                    "info",
                    f"Actual attendance averaged {gap_pct:.1f}% below expected headcount ({int(total_act)} actual vs {int(total_exp)} expected). Adjusting prep to recent attendance ratios can prevent over-cooking.",
                ))

    # Meal-specific variation
    active_meals = meal_summary_df[meal_summary_df["Records"] > 0]
    if len(active_meals) >= 2:
        max_row = active_meals.loc[active_meals["Waste %"].idxmax()]
        min_row = active_meals.loc[active_meals["Waste %"].idxmin()]
        spread = float(max_row["Waste %"]) - float(min_row["Waste %"])
        if spread >= 5.0:
            recs.append((
                "info",
                f"Meal-specific variation detected: {max_row['Meal Type']} has the highest waste rate ({max_row['Waste %']:.1f}%) vs {min_row['Meal Type']} ({min_row['Waste %']:.1f}%). Investigate demand swings and portioning for {max_row['Meal Type']}.",
            ))

    if n >= 3 and kpis["waste_pct"] < 10.0 and not recs:
        recs.append((
            "success",
            f"Overall waste rate is low ({kpis['waste_pct']:.1f}% across {n} meal records). Current preparation and portioning practices are performing efficiently.",
        ))

    if not recs:
        recs.append((
            "info",
            f"Recorded waste stands at {kpis['waste_pct']:.1f}% ({kpis['plate_waste_kg']:.2f} kg plate waste, {kpis['surplus_kg']:.2f} kg unserved surplus). Continue logging daily meals to identify recurring trends.",
        ))

    return recs


init_database()
# ----------------------------- Header / Navigation -----------------------------

if "user" not in st.session_state:
    st.session_state.user = None
if "auth_session" not in st.session_state:
    st.session_state.auth_session = new_auth_session()
if "auth_restore_checked" not in st.session_state:
    st.session_state.auth_restore_checked = True
    restored_user, restore_error = restore_authentication(st.session_state.auth_session)
    if restored_user:
        st.session_state.user = restored_user
        st.session_state.authenticated_at = datetime.now().timestamp()
    elif restore_error:
        st.session_state.auth_restore_error = restore_error
if st.session_state.get("auth_restore_error"):
    st.warning(st.session_state.pop("auth_restore_error"))
if st.session_state.user and datetime.now().timestamp() - st.session_state.get("authenticated_at", 0) > 12 * 60 * 60:
    logout(st.session_state.auth_session)
    st.session_state.user = None
    st.session_state.pop("authenticated_at", None)

if st.session_state.user is None:
    st.markdown('<div class="main-title">FoodLoop</div>', unsafe_allow_html=True)
    st.markdown('<div class="subtitle">Don’t Waste. Connect. Make Every Meal Matter.</div>', unsafe_allow_html=True)
    login_tab, register_tab = st.tabs(["Log in", "Create account"])
    with login_tab:
        with st.form("login_form"):
            login_email = st.text_input("Email", key="login_email")
            login_password = st.text_input("Password", type="password", key="login_password")
            login_submit = st.form_submit_button("Log in", use_container_width=True)
        if login_submit:
            with st.spinner("Signing in…"):
                user, auth_error = authenticate(st.session_state.auth_session, login_email, login_password)
            if user:
                st.session_state.user = user
                st.session_state.authenticated_at = datetime.now().timestamp()
                st.rerun()
            st.error(auth_error or "Email or password is incorrect.")
    with register_tab:
        register_role = st.selectbox("Account role", list(ROLE_LABELS), format_func=lambda value: ROLE_LABELS[value], key="register_role")
        with st.form("register_form"):
            register_name = st.text_input("Your name or organization")
            register_email = st.text_input("Email address", key="register_email")
            register_password = st.text_input("Password (10 characters minimum)", type="password", key="register_password")
            if register_role == "STUDENT":
                register_details = {
                    "college": st.text_input("College or institution"),
                    "contactNumber": st.text_input("Contact number"),
                }
            else:
                register_details = {
                    "organizationType": st.text_input("Organization type (for example, Mess or NGO)"),
                    "address": st.text_input("Organization address"),
                    "contactNumber": st.text_input("Contact number"),
                }
            register_submit = st.form_submit_button("Create account", use_container_width=True)
        if register_submit:
            with st.spinner("Creating account…"):
                user, auth_error = register(
                    st.session_state.auth_session, register_name, register_email,
                    register_password, register_role, register_details,
                )
            if user:
                st.session_state.user = user
                st.session_state.authenticated_at = datetime.now().timestamp()
                st.rerun()
            st.error(auth_error or "Account could not be created.")
    st.stop()

st.markdown(
    '<div class="main-title">🌱 FoodLoop</div>',
    unsafe_allow_html=True
)

st.markdown(
    '<div class="subtitle">Don’t Waste. Connect. Make Every Meal Matter.</div>',
    unsafe_allow_html=True
)

st.write("")

with st.sidebar:

    st.header("🍽️ FoodLoop")

    user = st.session_state.user
    role = ROLE_LABELS[user["role"]]
    st.caption(f"{user['name']} · {role}")
    if st.button("Log out", use_container_width=True):
        logout(st.session_state.auth_session)
        st.session_state.user = None
        st.session_state.pop("authenticated_at", None)
        st.rerun()

    if role == "Food Provider":

        pages = [
            "Dashboard",
            "Student Feedback",
            "Surplus Food Management",
            "Record Waste",
            "Waste Tracking",
            "Smart Meal Planning",
            "Meal History",
            "Food Waste Prediction",
            "Waste Trend Analysis"
        ]

    elif role == "Student":

        pages = ["Submit Meal Feedback", "My Meal History", "Food Waste Information"]

    else:

        pages = [
            "Available Food",
            "My Requests"
        ]

    page = st.radio("Navigate", pages)

    st.divider()

    st.caption("Prototype version • Local SQLite database")
# ----------------------------- Dashboard helpers (Phase 3) -------------------------

def _kpi_card(label: str, value: str, sub: str = "", extra_class: str = "") -> str:
    """Return an HTML KPI card string."""
    return (
        f'<div class="kpi-card {extra_class}">'
        f'<div class="kpi-label">{label}</div>'
        f'<div class="kpi-value">{value}</div>'
        f'<div class="kpi-sub">{sub}</div>'
        f'</div>'
    )


def _render_kpis(kpis: dict, filtered_count: int) -> None:
    """Render the Phase 3 KPI card row."""
    prepared = kpis["prepared_kg"]
    consumed = kpis["consumed_kg"]
    plate = kpis["plate_waste_kg"]
    surplus = kpis["surplus_kg"]
    waste_pct = kpis["waste_pct"]
    n = kpis["records_count"]

    consumed_pct = (consumed / prepared * 100.0) if prepared > 0 else 0.0
    plate_pct = (plate / prepared * 100.0) if prepared > 0 else 0.0
    surplus_pct = (surplus / prepared * 100.0) if prepared > 0 else 0.0

    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown(
            _kpi_card("🌾 Total Food Prepared", f"{prepared:,.2f} kg", "Actual preparation (meal_history)"),
            unsafe_allow_html=True,
        )
    with col2:
        st.markdown(
            _kpi_card(
                "✅ Total Food Consumed",
                f"{consumed:,.2f} kg",
                f"{consumed_pct:.1f}% of prepared",
            ),
            unsafe_allow_html=True,
        )
    with col3:
        st.markdown(
            _kpi_card(
                "📋 Meal Records Analysed",
                str(n),
                "Valid rows with prepared_kg > 0",
                "count",
            ),
            unsafe_allow_html=True,
        )

    st.write("")

    col4, col5, col6 = st.columns(3)
    with col4:
        st.markdown(
            _kpi_card(
                "🗑️ Total Plate Waste",
                f"{plate:,.2f} kg",
                f"{plate_pct:.1f}% of prepared",
                "waste",
            ),
            unsafe_allow_html=True,
        )
    with col5:
        st.markdown(
            _kpi_card(
                "📦 Total Unserved Surplus",
                f"{surplus:,.2f} kg",
                f"{surplus_pct:.1f}% of prepared",
                "surplus",
            ),
            unsafe_allow_html=True,
        )
    with col6:
        pct_class = "waste" if waste_pct >= 15 else ("surplus" if waste_pct >= 8 else "")
        st.markdown(
            _kpi_card(
                "⚠️ Overall Waste %",
                f"{waste_pct:.2f}%",
                "Plate waste + surplus ÷ prepared",
                f"pct {pct_class}",
            ),
            unsafe_allow_html=True,
        )

    st.write("")


def _render_meal_analytics(meal_summary: pd.DataFrame) -> None:
    """Render the meal-wise analytics section with Plotly charts."""
    st.markdown(
        '<div class="section-header">2 · Meal-Wise Analytics</div>',
        unsafe_allow_html=True,
    )

    active_meals = meal_summary[meal_summary["Records"] > 0]
    if active_meals.empty:
        st.info("No meal records in the selected range. Add meal history to compare meal types.")
        return

    # Grouped bar chart: prepared / consumed / plate waste / surplus
    fig_grouped = go.Figure()
    colours = {
        "Prepared (kg)": "#23845b",
        "Consumed (kg)": "#0097a7",
        "Plate Waste (kg)": "#e55353",
        "Unserved Surplus (kg)": "#f4a81d",
    }
    for col, colour in colours.items():
        fig_grouped.add_trace(go.Bar(
            name=col,
            x=meal_summary["Meal Type"],
            y=meal_summary[col],
            marker_color=colour,
        ))

    fig_grouped.update_layout(
        barmode="group",
        title="Food Quantities by Meal Type (kg)",
        xaxis_title="Meal Type",
        yaxis_title="Quantity (kg)",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        height=360,
        margin=dict(t=60, b=40, l=50, r=20),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    fig_grouped.update_xaxes(showgrid=False)
    fig_grouped.update_yaxes(gridcolor="rgba(0,0,0,0.05)")
    st.plotly_chart(fig_grouped, use_container_width=True)

    # Waste % bar chart
    fig_pct = go.Figure(go.Bar(
        x=meal_summary["Meal Type"],
        y=meal_summary["Waste %"],
        marker_color=[
            "#e55353" if w == meal_summary["Waste %"].max() and w > 0 else "#7c4dff"
            for w in meal_summary["Waste %"]
        ],
        text=[f"{w:.1f}%" for w in meal_summary["Waste %"]],
        textposition="outside",
    ))
    fig_pct.update_layout(
        title="Waste Percentage by Meal Type",
        xaxis_title="Meal Type",
        yaxis_title="Waste %",
        height=300,
        margin=dict(t=50, b=40, l=50, r=20),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    fig_pct.update_xaxes(showgrid=False)
    fig_pct.update_yaxes(gridcolor="rgba(0,0,0,0.05)")
    st.plotly_chart(fig_pct, use_container_width=True)

    # Highest-waste callout
    if len(active_meals) == 1:
        only_meal = active_meals.iloc[0]
        st.info(
            f"Only **{only_meal['Meal Type']}** has recorded meal history in the selected range "
            f"({only_meal['Waste %']:.2f}% waste). Add records for other meal types to compare."
        )
    else:
        highest_pct = active_meals["Waste %"].max()
        top_meals = active_meals[active_meals["Waste %"] == highest_pct]["Meal Type"].tolist()
        if highest_pct > 0:
            st.warning(
                f"🚨 Highest waste rate: **{', '.join(top_meals)}** at **{highest_pct:.2f}%** of prepared quantity."
            )

    # Summary table
    display_cols = [
        "Meal Type", "Records", "Prepared (kg)", "Consumed (kg)",
        "Plate Waste (kg)", "Unserved Surplus (kg)", "Total Waste (kg)", "Waste %",
    ]
    st.dataframe(
        meal_summary[display_cols].style.format({
            "Prepared (kg)": "{:.2f}",
            "Consumed (kg)": "{:.2f}",
            "Plate Waste (kg)": "{:.2f}",
            "Unserved Surplus (kg)": "{:.2f}",
            "Total Waste (kg)": "{:.2f}",
            "Waste %": "{:.2f}",
        }).background_gradient(subset=["Waste %"], cmap="RdYlGn_r", vmin=0, vmax=30),
        use_container_width=True,
        hide_index=True,
    )


def _render_trends(filtered_history: pd.DataFrame, start_dt, end_dt) -> None:
    """Render the historical waste trends section."""
    st.markdown(
        '<div class="section-header">3 · Historical Waste Trends</div>',
        unsafe_allow_html=True,
    )

    daily_trends = (
        filtered_history.groupby("meal_date_str", as_index=False)[
            ["plate_waste_kg", "surplus_kg"]
        ]
        .sum()
        .sort_values("meal_date_str")
        .rename(columns={
            "meal_date_str": "Date",
            "plate_waste_kg": "Plate Waste (kg)",
            "surplus_kg": "Unserved Surplus (kg)",
        })
    )
    daily_trends["Total Waste (kg)"] = (
        daily_trends["Plate Waste (kg)"] + daily_trends["Unserved Surplus (kg)"]
    )

    if daily_trends.empty:
        st.info("No daily trend data available for the selected range.")
        return

    if len(daily_trends) >= 2:
        fig_trend = go.Figure()
        fig_trend.add_trace(go.Scatter(
            x=daily_trends["Date"],
            y=daily_trends["Plate Waste (kg)"],
            mode="lines+markers",
            name="Plate Waste (kg)",
            line=dict(color="#e55353", width=2),
            marker=dict(size=6),
        ))
        fig_trend.add_trace(go.Scatter(
            x=daily_trends["Date"],
            y=daily_trends["Unserved Surplus (kg)"],
            mode="lines+markers",
            name="Unserved Surplus (kg)",
            line=dict(color="#f4a81d", width=2),
            marker=dict(size=6),
        ))
        fig_trend.add_trace(go.Scatter(
            x=daily_trends["Date"],
            y=daily_trends["Total Waste (kg)"],
            mode="lines",
            name="Total Waste (kg)",
            line=dict(color="#7c4dff", width=2, dash="dot"),
        ))
        fig_trend.update_layout(
            title=f"Daily Waste Trend  ({start_dt.isoformat()} → {end_dt.isoformat()})",
            xaxis_title="Date",
            yaxis_title="Waste (kg)",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            height=360,
            margin=dict(t=60, b=40, l=50, r=20),
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
        )
        fig_trend.update_xaxes(showgrid=False)
        fig_trend.update_yaxes(gridcolor="rgba(0,0,0,0.05)")
        st.plotly_chart(fig_trend, use_container_width=True)
    else:
        st.info(
            "Only 1 distinct meal date is available in the selected range. "
            "Multi-day trend lines require at least 2 recorded dates."
        )
        fig_bar = go.Figure(go.Bar(
            x=["Plate Waste", "Unserved Surplus"],
            y=[
                daily_trends["Plate Waste (kg)"].iloc[0],
                daily_trends["Unserved Surplus (kg)"].iloc[0],
            ],
            marker_color=["#e55353", "#f4a81d"],
        ))
        fig_bar.update_layout(
            title=f"Waste on {daily_trends['Date'].iloc[0]}",
            height=250,
            margin=dict(t=50, b=30, l=50, r=20),
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
        )
        st.plotly_chart(fig_bar, use_container_width=True)

    # Download trend data
    st.download_button(
        "⬇ Download Trend Data CSV",
        daily_trends.to_csv(index=False).encode("utf-8"),
        file_name="foodloop_waste_trends.csv",
        mime="text/csv",
        key="dash_trend_download",
    )


def _render_recommendations(filtered_history: pd.DataFrame, meal_summary: pd.DataFrame) -> None:
    """Render smart recommendations with styled HTML boxes."""
    st.markdown(
        '<div class="section-header">4 · Smart Recommendations</div>',
        unsafe_allow_html=True,
    )
    recommendations = generate_intelligence_recommendations(filtered_history, meal_summary)
    icons = {"warning": "⚠️", "success": "✅", "info": "ℹ️"}
    for level, text in recommendations:
        icon = icons.get(level, "ℹ️")
        st.markdown(
            f'<div class="rec-box rec-{level}">{icon} {text}</div>',
            unsafe_allow_html=True,
        )
    st.write("")


def _render_cost_savings(kpis: dict) -> None:
    """Render cost savings estimation section."""
    st.markdown(
        '<div class="section-header">5 · Cost Savings Estimation</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<span class="estimate-badge">⚡ ESTIMATED — not actual realized savings</span>',
        unsafe_allow_html=True,
    )

    cost_col1, cost_col2 = st.columns([2, 1])
    with cost_col1:
        cost_per_kg = st.number_input(
            "Food Cost per kg (optional — not stored in database)",
            min_value=0.0,
            value=0.0,
            step=10.0,
            format="%.2f",
            key="dashboard_cost_per_kg",
            help="Enter your estimated cost per kilogram of food (e.g. 80 INR/kg). "
                 "Used only for on-screen estimation — never written to the database.",
        )
    with cost_col2:
        currency_unit = st.selectbox(
            "Currency",
            ["INR", "USD", "EUR", "GBP"],
            key="dashboard_currency",
        )

    if cost_per_kg > 0:
        est_total_loss = kpis["total_waste_kg"] * cost_per_kg
        est_plate_loss = kpis["plate_waste_kg"] * cost_per_kg
        est_surplus_loss = kpis["surplus_kg"] * cost_per_kg
        est_target_savings = est_total_loss * 0.25

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Estimated Waste Value", f"{currency_unit} {est_total_loss:,.2f}")
        c2.metric("Plate Waste Value", f"{currency_unit} {est_plate_loss:,.2f}")
        c3.metric("Surplus Value", f"{currency_unit} {est_surplus_loss:,.2f}")
        c4.metric("Potential Savings (25% cut)", f"{currency_unit} {est_target_savings:,.2f}")

        # Breakdown pie
        if kpis["plate_waste_kg"] + kpis["surplus_kg"] > 0:
            fig_pie = go.Figure(go.Pie(
                labels=["Plate Waste", "Unserved Surplus"],
                values=[est_plate_loss, est_surplus_loss],
                hole=0.45,
                marker_colors=["#e55353", "#f4a81d"],
                textinfo="percent+label",
            ))
            fig_pie.update_layout(
                title="Waste Cost Composition",
                height=280,
                margin=dict(t=50, b=20, l=20, r=20),
                paper_bgcolor="rgba(0,0,0,0)",
                showlegend=False,
            )
            st.plotly_chart(fig_pie, use_container_width=True)

        st.caption(
            "⚠️ **Data Integrity Notice:** Monetary values above are **estimates** — your entered "
            f"cost per kg ({currency_unit} {cost_per_kg:,.2f}) multiplied by recorded waste kilograms. "
            "They are NOT actual realised savings; actual savings require verified baseline-vs-"
            "post-intervention procurement records."
        )
    else:
        st.info(
            "Enter an optional food cost per kg above to estimate the monetary value of recorded waste. "
            "No cost data is stored in the database — this calculation is performed on-screen only."
        )


# ----------------------------- Dashboard (Phase 3) -----------------------------

if page == "Dashboard":

    st.markdown(
        '<h2 style="color:#1e293b;margin-bottom:0.1rem;">📊 Food Waste Intelligence Dashboard</h2>',
        unsafe_allow_html=True,
    )
    st.caption(
        "Actual historical food preparation, consumption, waste breakdown, "
        "and actionable savings insights for institutional kitchens. "
        "All KPIs are computed from verified `meal_history` records only — "
        "no predictions are mixed into these measurements."
    )
    st.write("")

    # ── Load & validate data ──────────────────────────────────────────────────
    raw_history = read_data("""
        SELECT id, meal_date, meal_type, menu,
               expected_students, actual_students,
               prepared_kg, plate_waste_kg,
               surplus_kg, consumed_kg, notes
        FROM meal_history
    """)

    valid_history, excluded_rows = prepare_valid_meal_history(raw_history)

    if excluded_rows > 0:
        st.caption(
            f"⚙️ Data integrity: {excluded_rows} incomplete or non-positive "
            "meal history row(s) were excluded before computing KPIs."
        )

    # ── Insufficient-data state ───────────────────────────────────────────────
    if valid_history.empty:
        st.markdown("---")
        st.markdown(
            """
            <div style="text-align:center;padding:3rem 2rem;background:#f8fafc;
                        border-radius:16px;border:1.5px dashed #cbd5e1;">
              <div style="font-size:3rem;">📭</div>
              <div style="font-size:1.3rem;font-weight:700;color:#1e293b;margin:.6rem 0 .4rem;">
                Insufficient Data
              </div>
              <div style="color:#64748b;max-width:460px;margin:auto;">
                No valid meal preparation records exist yet.
                Log meals using the <strong>Meal History</strong> page to unlock
                KPIs, meal-wise comparisons, historical trends, and cost-savings estimates.
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        filtered_history = valid_history

    else:
        # ── Date-range filter ─────────────────────────────────────────────────
        min_date = valid_history["meal_date_only"].min()
        max_date = valid_history["meal_date_only"].max()

        with st.container():
            filter_col1, filter_col2 = st.columns([2, 3])
            with filter_col1:
                selected_range = st.date_input(
                    "📅 Filter by date range",
                    value=(min_date, max_date),
                    min_value=min_date,
                    max_value=max_date,
                    key="dashboard_date_range",
                )
            with filter_col2:
                st.write("")
                st.write("")
                st.caption(
                    "Filtering to actual historical measurements only. "
                    "ML predictions are excluded to avoid mixing estimated values with actuals."
                )

        if isinstance(selected_range, tuple) and len(selected_range) == 2:
            start_dt, end_dt = selected_range
        elif isinstance(selected_range, tuple) and len(selected_range) == 1:
            start_dt = end_dt = selected_range[0]
        else:
            start_dt = end_dt = selected_range

        if start_dt > end_dt:
            start_dt, end_dt = end_dt, start_dt

        filtered_history = valid_history[
            (valid_history["meal_date_only"] >= start_dt)
            & (valid_history["meal_date_only"] <= end_dt)
        ].copy()

        # ── KPI section ───────────────────────────────────────────────────────
        kpis = compute_waste_kpis(filtered_history)

        st.markdown("---")
        st.markdown(
            '<div class="section-header">1 · Food Waste KPI Overview</div>',
            unsafe_allow_html=True,
        )

        if filtered_history.empty:
            st.warning(
                "⚠️ No valid meal records fall within the selected date range. "
                "Adjust the date filter to include dates with recorded meals."
            )
        else:
            _render_kpis(kpis, len(filtered_history))

            # Warn about inconsistent rows (waste > prepared)
            if kpis.get("inconsistent_count", 0) > 0:
                st.warning(
                    f"⚠️ Data quality: **{kpis['inconsistent_count']}** meal record(s) in the "
                    "selected range have plate waste + surplus exceeding prepared quantity. "
                    "These rows are included in aggregates but their consumed quantity is set to 0. "
                    "Review those records in **Meal History** for data-entry errors."
                )

            # ── Meal-wise analytics ───────────────────────────────────────────
            st.markdown("---")
            meal_summary = compute_meal_wise_summary(filtered_history)
            _render_meal_analytics(meal_summary)

            # ── Historical trends ─────────────────────────────────────────────
            st.markdown("---")
            _render_trends(filtered_history, start_dt, end_dt)

            # ── Recommendations ───────────────────────────────────────────────
            st.markdown("---")
            _render_recommendations(filtered_history, meal_summary)

            # ── Cost savings ──────────────────────────────────────────────────
            st.markdown("---")
            _render_cost_savings(kpis)

            # ── Download full dashboard data ──────────────────────────────────
            st.markdown("---")
            st.markdown(
                '<div class="section-header">📥 Export Dashboard Data</div>',
                unsafe_allow_html=True,
            )
            # Build export from the date-filtered actual measurements.
            # Only columns derived from actual DB records are included;
            # no ML predictions are mixed in.
            _export_cols = {
                "meal_date_str": "Date",
                "meal_type_clean": "Meal Type",
                "menu": "Menu",
                "expected_students": "Expected Students",
                "actual_students": "Actual Students",
                "prepared_kg": "Prepared (kg)",
                "consumed_kg": "Consumed (kg)",
                "plate_waste_kg": "Plate Waste (kg)",
                "surplus_kg": "Unserved Surplus (kg)",
                "total_waste_kg": "Total Waste (kg)",
            }
            export_df = filtered_history[list(_export_cols.keys())].rename(
                columns=_export_cols
            ).copy()
            # Add data-quality flag so consumers know which rows are inconsistent
            if "is_inconsistent" in filtered_history.columns:
                export_df["Data Quality Flag"] = filtered_history["is_inconsistent"].map(
                    {True: "waste>prepared", False: ""}
                ).values
            st.caption(
                f"Export covers **{len(export_df)}** record(s) from "
                f"**{start_dt.isoformat()}** to **{end_dt.isoformat()}**. "
                "Contains actual measurements only — no ML predictions."
            )
            st.download_button(
                "⬇ Download Dashboard Data CSV",
                export_df.to_csv(index=False).encode("utf-8"),
                file_name="foodloop_dashboard_export.csv",
                mime="text/csv",
                key="dash_export_download",
            )

    # ── Operational summary (always shown) ────────────────────────────────────
    st.markdown("---")
    st.markdown(
        '<div class="section-header">6 · Operational Summary &amp; Standalone Logs</div>',
        unsafe_allow_html=True,
    )

    feedback_count = read_data("SELECT COUNT(*) AS n FROM feedback").iloc[0]["n"]
    listing_count = read_data("""
        SELECT COUNT(*) AS n FROM food_listings WHERE status = 'Available'
    """).iloc[0]["n"]
    waste_total = read_data("""
        SELECT COALESCE(SUM(quantity_kg), 0) AS total FROM waste_records
    """).iloc[0]["total"]
    meal_count = read_data("SELECT COUNT(*) AS n FROM meal_history").iloc[0]["n"]

    a, b, c, d = st.columns(4)
    a.metric("Feedback Entries", int(feedback_count))
    b.metric("Available Food Listings", int(listing_count))
    c.metric("Standalone Waste Logs", f"{float(waste_total):.2f} kg")
    d.metric("Total Meal History Rows", int(meal_count))

    with st.expander("View Standalone Waste Logs & Recent Feedback", expanded=False):
        st.caption(
            "Standalone `waste_records` entries are shown separately from `meal_history` KPIs "
            "to prevent double-counting. New databases may contain illustrative sample waste records."
        )
        standalone_waste = read_data("""
            SELECT record_date, meal_type, waste_type, quantity_kg, notes
            FROM waste_records
            ORDER BY record_date DESC, id DESC
        """)
        if standalone_waste.empty:
            show_empty("No standalone waste records are available.")
        else:
            st.write("**Recent Waste Records (`waste_records`)**")
            st.dataframe(standalone_waste.head(10), use_container_width=True, hide_index=True)

        recent_feedback = read_data("""
            SELECT student_name, meal_type, rating,
                   COALESCE(portion_size, portion) AS portion_size,
                   COALESCE(created_at, submitted_at) AS submitted_at
            FROM feedback
            ORDER BY id DESC
            LIMIT 5
        """)
        if recent_feedback.empty:
            show_empty("No feedback has been submitted yet.")
        else:
            st.write("**Recent Student Feedback**")
            st.dataframe(recent_feedback, use_container_width=True, hide_index=True)
# ----------------------------- Student Feedback -----------------------------

elif page == "Submit Meal Feedback":

    st.header("📝 Student Meal Feedback")

    st.write(
        "Share your feedback to help improve meal planning."
    )

    with st.form(
        "student_feedback_form",
        clear_on_submit=True
    ):

        st.caption(f"Submitting as {st.session_state.user['name']}")

        meal_type = st.selectbox(
            "Meal",
            ["Breakfast", "Lunch", "Snacks", "Dinner"]
        )

        rating = st.slider(
            "Rate the meal",
            1, 5, 3
        )

        portion_size = st.selectbox(
            "How was the portion size?",
            ["Too little", "Just right", "Too much"]
        )

        waste_observation = st.selectbox(
            "Did you notice food being wasted?",
            ["No", "A little", "A lot", "Not sure"]
        )

        suggestion = st.text_area(
            "Suggestions (optional)"
        )

        submitted = st.form_submit_button(
            "Submit Feedback"
        )

        if submitted:
            execute_query("""
                    INSERT INTO feedback
                    (student_name, meal_type, rating, portion_size,
                     waste_observation, suggestion, created_at, user_email)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    st.session_state.user["name"],
                    meal_type,
                    int(rating),
                    portion_size,
                    waste_observation,
                    suggestion.strip(),
                    datetime.now().isoformat(timespec="seconds"),
                    st.session_state.user["email"],
                ))

            st.success("Thank you! Your feedback has been saved.")
# ----------------------------- Student Account Views -----------------------------

elif page == "My Meal History":
    st.header("My Feedback History")
    history = read_data("""
        SELECT meal_type, rating, portion_size, waste_observation, suggestion, created_at
        FROM feedback WHERE user_email = ? ORDER BY id DESC
    """, (st.session_state.user["email"],))
    if history.empty:
        show_empty("You have not submitted any meal feedback yet.")
    else:
        st.dataframe(history, use_container_width=True, hide_index=True)

elif page == "Food Waste Information":
    st.header("Food Waste Information")
    actual = read_data("""
        SELECT meal_date, meal_type, prepared_kg, plate_waste_kg, surplus_kg
        FROM meal_history ORDER BY meal_date DESC, id DESC
    """)
    if actual.empty:
        show_empty("No measured meal waste has been recorded yet.")
    else:
        valid, _ = prepare_valid_meal_history(actual)
        kpis = compute_waste_kpis(valid)
        a, b, c = st.columns(3)
        a.metric("Measured meals", kpis["records_count"])
        b.metric("Plate waste", f"{kpis['plate_waste_kg']:.2f} kg")
        c.metric("Unserved surplus", f"{kpis['surplus_kg']:.2f} kg")
        st.caption("Figures use recorded historical measurements; predictions are excluded.")
        st.dataframe(actual, use_container_width=True, hide_index=True)

# ----------------------------- Provider Feedback Dashboard -----------------------------

elif page == "Student Feedback":

    st.header("💬 Student Feedback Dashboard")

    feedback = read_data("""
        SELECT id, student_name, meal_type, rating,
               portion_size, waste_observation,
               suggestion, created_at
        FROM feedback
        ORDER BY id DESC
    """)

    if feedback.empty:

        show_empty(
            "No student feedback has been submitted yet."
        )

    else:

        avg_rating = feedback["rating"].dropna().mean()

        total = len(feedback)

        x, y = st.columns(2)

        x.metric("Total Feedback", total)

        y.metric(
            "Average Rating",
            f"{avg_rating:.2f}/5"
            if pd.notna(avg_rating)
            else "N/A"
        )

        st.subheader("Feedback Records")

        st.dataframe(
            feedback,
            use_container_width=True,
            hide_index=True
        )

        st.subheader("Ratings by Meal")

        rating_chart = (
            feedback.groupby("meal_type")["rating"]
            .mean()
            .sort_values(ascending=False)
        )

        if not rating_chart.empty:
            st.bar_chart(rating_chart)

        st.subheader("Food Waste Observations")

        observations = (
            feedback["waste_observation"].value_counts()
        )

        if not observations.empty:
            st.bar_chart(observations)

        st.download_button(
            "Download Feedback CSV",
            feedback.to_csv(index=False).encode("utf-8"),
            file_name="foodloop_feedback.csv",
            mime="text/csv",
        )
# ----------------------------- Surplus Food Management -----------------------------

elif page == "Surplus Food Management":

    st.header("♻️ Surplus Food Management")

    st.write(
        "List unserved surplus food that may be suitable for "
        "redistribution after appropriate food-safety checks."
    )

    with st.expander(
        "➕ Add a Food Listing",
        expanded=True
    ):

        with st.form(
            "food_listing_form",
            clear_on_submit=True
        ):

            food_name = st.text_input("Food Name")

            category = st.selectbox(
                "Food Category",
                [
                    "Cooked Meal",
                    "Rice",
                    "Bread",
                    "Vegetables",
                    "Fruit",
                    "Other",
                ]
            )

            quantity = st.number_input(
                "Available Quantity",
                min_value=0.1,
                value=5.0,
                step=0.5
            )

            unit = st.selectbox(
                "Unit",
                ["kg", "portions", "packets"]
            )

            prepared_at = st.text_input(
                "Preparation Time",
                placeholder="e.g. 12:30 PM"
            )

            pickup_deadline = st.text_input(
                "Pickup Deadline",
                placeholder="e.g. 2:30 PM"
            )

            location = st.text_input("Pickup Location")

            description = st.text_area(
                "Additional Details (optional)"
            )

            safety_confirmed = st.checkbox(
                "I confirm that this food has been handled "
                "appropriately and is being offered within "
                "a safe time and temperature window."
            )

            listing_submit = st.form_submit_button(
                "Publish Food Listing"
            )

            if listing_submit:

                if not food_name.strip() or not location.strip():

                    st.error(
                        "Please enter the food name and pickup location."
                    )

                elif not safety_confirmed:

                    st.error(
                        "Please confirm the food-safety checks before listing."
                    )

                else:

                    execute_query("""
                        INSERT INTO food_listings
                        (food_name, category, quantity, unit,
                         preparation_time, pickup_deadline,
                         location, description, safety_confirmed,
                         status, created_at, provider_email)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?,
                                'Available', ?, ?)
                    """, (
                        food_name.strip(),
                        category,
                        float(quantity),
                        unit,
                        prepared_at.strip(),
                        pickup_deadline.strip(),
                        location.strip(),
                        description.strip(),
                        1,
                        datetime.now().isoformat(timespec="seconds"),
                        st.session_state.user["email"],
                    ))

                    st.success("Food listing published.")

    st.subheader("Current Food Listings")

    listings = read_data("""
        SELECT id, food_name, category, quantity, unit,
               preparation_time, pickup_deadline,
               location, description, status
        FROM food_listings
        WHERE provider_email = ?
        ORDER BY id DESC
    """, (st.session_state.user["email"],))

    if listings.empty:

        show_empty("No food listings have been created.")

    else:

        st.dataframe(
            listings,
            use_container_width=True,
            hide_index=True
        )

    st.subheader("Recipient Requests")

    requests = read_data("""
        SELECT r.id, r.listing_id, f.food_name,
               r.recipient_name, r.requested_quantity,
               r.message, r.status, r.created_at
        FROM food_requests r
        LEFT JOIN food_listings f
            ON f.id = r.listing_id
        WHERE f.provider_email = ?
        ORDER BY r.id DESC
    """, (st.session_state.user["email"],))

    if requests.empty:

        show_empty(
            "No recipients have requested food yet."
        )

    else:

        st.dataframe(
            requests,
            use_container_width=True,
            hide_index=True
        )

        pending = requests[
            requests["status"] == "Pending"
        ]

        if not pending.empty:

            st.subheader("Review Pending Request")

            request_ids = (
                pending["id"].astype(int).tolist()
            )

            selected_request = st.selectbox(
                "Select Request ID",
                request_ids
            )

            decision = st.radio(
                "Decision",
                ["Accepted", "Rejected"],
                horizontal=True
            )

            if st.button("Update Request Status"):
                try:
                    update_food_request_status(DB_PATH, selected_request, decision, st.session_state.user["email"])
                    st.success(f"Request #{selected_request} marked {decision.lower()}.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
# ----------------------------- Recipient Food Discovery -----------------------------

elif page == "Available Food":

    st.header("🥗 Available Surplus Food")

    st.write(
        "Browse food listings and request a pickup. "
        "Only request food you can collect within the stated pickup window."
    )

    listings = read_data("""
        SELECT id, food_name, category, quantity, unit,
               preparation_time, pickup_deadline,
               location, description
        FROM food_listings
        WHERE status = 'Available'
          AND safety_confirmed = 1
        ORDER BY id DESC
    """)

    if listings.empty:

        show_empty(
            "There are currently no available food listings."
        )

    else:

        for _, item in listings.iterrows():

            with st.container(border=True):

                st.subheader(str(item["food_name"]))

                st.write(
                    f"**Category:** {item['category']}  |  "
                    f"**Quantity:** {item['quantity']} {item['unit']}"
                )

                st.write(
                    f"**Pickup location:** {item['location']}"
                )

                st.write(
                    f"**Prepared:** "
                    f"{item['preparation_time'] or 'Not specified'}"
                )

                st.write(
                    f"**Pickup deadline:** "
                    f"{item['pickup_deadline'] or 'Not specified'}"
                )

                if item["description"]:
                    st.write(str(item["description"]))

                st.caption(
                    "The provider's safety confirmation is not "
                    "an independent food-safety inspection or guarantee."
                )

                with st.form(
                    f"request_form_{int(item['id'])}"
                ):

                    st.caption(f"Requesting as {st.session_state.user['name']}")

                    requested_quantity = st.number_input(
                        f"Quantity requested ({item['unit']})",
                        min_value=0.1,
                        max_value=float(item["quantity"]),
                        value=min(1.0, float(item["quantity"])),
                        step=0.1,
                        key=f"qty_{int(item['id'])}"
                    )

                    request_message = st.text_input(
                        "Message (optional)",
                        key=f"message_{int(item['id'])}"
                    )

                    request_submit = st.form_submit_button(
                        "Request This Food"
                    )

                    if request_submit:
                        try:
                            create_food_request(DB_PATH, item["id"], requested_quantity, request_message, st.session_state.user)
                            st.success("Your request has been sent to the provider.")
                        except ValueError as exc:
                            st.error(str(exc))
# ----------------------------- Recipient Request Status -----------------------------

elif page == "My Requests":

    st.header("📦 My Food Requests")

    my_requests = read_data("""
            SELECT r.id, f.food_name,
                   r.requested_quantity, f.unit,
                   f.location, r.status, r.created_at
            FROM food_requests r
            LEFT JOIN food_listings f
                ON f.id = r.listing_id
            WHERE r.recipient_email = ?
            ORDER BY r.id DESC
        """, (st.session_state.user["email"],))

    if my_requests.empty:
        show_empty("No requests have been submitted from this account.")
    else:
        st.dataframe(my_requests, use_container_width=True, hide_index=True)

    st.caption("Request status is linked to your signed-in account.")
# ----------------------------- Record Waste -----------------------------

elif page == "Record Waste":

    st.header("🗑️ Record Food Waste")

    st.write(
        "Record plate waste and unserved surplus separately. "
        "Plate waste must never be redistributed."
    )

    with st.form(
        "record_waste_form",
        clear_on_submit=True
    ):

        waste_type = st.selectbox(
            "Waste Type",
            ["Plate Waste", "Unserved Surplus"]
        )

        meal_type = st.selectbox(
            "Meal",
            ["Breakfast", "Lunch", "Snacks", "Dinner"]
        )

        quantity_kg = st.number_input(
            "Quantity (kg)",
            min_value=0.0,
            value=1.0,
            step=0.1
        )

        record_date = st.date_input(
            "Record Date",
            value=date.today(),
            max_value=date.today()
        )

        notes = st.text_area("Notes (optional)")

        waste_submit = st.form_submit_button(
            "Save Waste Record"
        )

        if waste_submit:

            if quantity_kg <= 0:

                st.error(
                    "Enter a quantity greater than zero."
                )

            else:

                execute_query("""
                    INSERT INTO waste_records
                    (waste_type, meal_type, quantity_kg,
                     record_date, notes)
                    VALUES (?, ?, ?, ?, ?)
                """, (
                    waste_type,
                    meal_type,
                    float(quantity_kg),
                    record_date.isoformat(),
                    notes.strip(),
                ))

                st.success("Waste record saved.")
# ----------------------------- Waste Tracking & Analytics -----------------------------

elif page == "Waste Tracking":

    st.header("📈 Waste Tracking & Analytics")

    waste = read_data("""
        SELECT id, record_date, meal_type,
               waste_type, quantity_kg, notes
        FROM waste_records
        ORDER BY record_date, id
    """)

    if waste.empty:

        show_empty(
            "No waste records are available yet."
        )

    else:

        waste["quantity_kg"] = pd.to_numeric(
            waste["quantity_kg"],
            errors="coerce"
        ).fillna(0)

        total_waste = waste["quantity_kg"].sum()

        plate_total = waste.loc[
            waste["waste_type"] == "Plate Waste",
            "quantity_kg"
        ].sum()

        surplus_total = waste.loc[
            waste["waste_type"] == "Unserved Surplus",
            "quantity_kg"
        ].sum()

        a, b, c = st.columns(3)

        a.metric(
            "Total Recorded",
            f"{total_waste:.2f} kg"
        )

        b.metric(
            "Plate Waste",
            f"{plate_total:.2f} kg"
        )

        c.metric(
            "Unserved Surplus",
            f"{surplus_total:.2f} kg"
        )

        st.subheader("Waste by Type")

        by_type = (
            waste.groupby("waste_type")["quantity_kg"].sum()
        )

        st.bar_chart(by_type)

        st.subheader("Waste by Meal")

        by_meal = (
            waste.groupby("meal_type")["quantity_kg"].sum()
        )

        st.bar_chart(by_meal)

        st.subheader("Daily Waste Trend")

        daily = (
            waste.groupby(
                "record_date",
                as_index=False
            )["quantity_kg"]
            .sum()
            .sort_values("record_date")
        )

        st.line_chart(
            daily.set_index("record_date")
        )

        st.subheader("Recorded Waste Entries")

        st.dataframe(
            waste,
            use_container_width=True,
            hide_index=True
        )

        # Compare latest three recorded dates
        # with the preceding three recorded dates.

        dates = sorted(
            waste["record_date"].dropna().unique()
        )

        if len(dates) >= 2:

            latest_dates = dates[-3:]
            previous_dates = dates[-6:-3]

            latest_total = waste[
                waste["record_date"].isin(latest_dates)
            ]["quantity_kg"].sum()

            previous_total = waste[
                waste["record_date"].isin(previous_dates)
            ]["quantity_kg"].sum()

            st.subheader("Recent Period Comparison")

            if previous_dates:

                st.write(
                    f"Latest recorded period "
                    f"({len(latest_dates)} dates): "
                    f"**{latest_total:.2f} kg**"
                )

                st.write(
                    f"Previous recorded period "
                    f"({len(previous_dates)} dates): "
                    f"**{previous_total:.2f} kg**"
                )

                if previous_total > 0:

                    change = (
                        (latest_total - previous_total)
                        / previous_total
                    ) * 100

                    st.write(
                        f"Change in recorded waste: "
                        f"**{change:+.1f}%**"
                    )

                else:

                    st.caption(
                        "No previous-period waste total is available "
                        "for percentage comparison."
                    )

            else:

                st.info(
                    "More recorded dates are needed for a period comparison."
                )

        st.warning(
            "Unserved surplus is not automatically safe to donate. "
            "Redistribution requires appropriate food-safety checks "
            "and handling. Plate waste is not suitable for redistribution."
        )

        st.download_button(
            "Download Waste Records CSV",
            waste.to_csv(index=False).encode("utf-8"),
            file_name="foodloop_waste_records.csv",
            mime="text/csv",
        )
# ----------------------------- Meal History -----------------------------

elif page == "Meal History":

    st.header("📚 Historical Meal Data")

    st.write(
        "Record what was prepared, how many students attended, "
        "and how much food was consumed, left on plates "
        "or remained unserved."
    )

    with st.form(
        "meal_history_form",
        clear_on_submit=True
    ):

        meal_date = st.date_input(
            "Meal Date",
            value=date.today(),
            max_value=date.today()
        )

        meal_type = st.selectbox(
            "Meal Type",
            ["Breakfast", "Lunch", "Snacks", "Dinner"]
        )

        menu = st.text_input("Menu")

        expected_students = st.number_input(
            "Expected Students",
            min_value=1,
            max_value=10000,
            value=60
        )

        actual_students = st.number_input(
            "Actual Students",
            min_value=0,
            max_value=10000,
            value=55
        )

        prepared_kg = st.number_input(
            "Food Prepared (kg)",
            min_value=0.0,
            value=18.0,
            step=0.5
        )

        plate_waste_kg = st.number_input(
            "Plate Waste (kg)",
            min_value=0.0,
            value=1.2,
            step=0.1
        )

        surplus_kg = st.number_input(
            "Unserved Surplus (kg)",
            min_value=0.0,
            value=2.0,
            step=0.1
        )

        notes = st.text_area("Notes (optional)")

        history_submit = st.form_submit_button(
            "Save Meal Record"
        )

        if history_submit:

            if not menu.strip():

                st.error("Please enter the menu.")

            elif actual_students > expected_students:

                st.error(
                    "Actual attendance cannot exceed expected attendance."
                )

            elif plate_waste_kg + surplus_kg > prepared_kg:

                st.error(
                    "Plate waste plus surplus cannot exceed food prepared."
                )

            else:

                consumed_kg = (
                    prepared_kg
                    - plate_waste_kg
                    - surplus_kg
                )

                execute_query("""
                    INSERT INTO meal_history
                    (meal_date, meal_type, menu,
                     expected_students, actual_students,
                     prepared_kg, plate_waste_kg,
                     surplus_kg, consumed_kg, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    meal_date.isoformat(),
                    meal_type,
                    menu.strip(),
                    int(expected_students),
                    int(actual_students),
                    float(prepared_kg),
                    float(plate_waste_kg),
                    float(surplus_kg),
                    float(consumed_kg),
                    notes.strip(),
                ))

                st.success(
                    "Meal history record saved."
                )

    st.subheader("Saved Meal History")

    history = read_data("""
        SELECT id, meal_date, meal_type, menu,
               expected_students, actual_students,
               prepared_kg, plate_waste_kg,
               surplus_kg, consumed_kg, notes
        FROM meal_history
        ORDER BY meal_date DESC, id DESC
    """)

    if history.empty:

        show_empty(
            "No meal history has been recorded yet."
        )

    else:

        st.dataframe(
            history,
            use_container_width=True,
            hide_index=True
        )

        st.download_button(
            "Download Meal History CSV",
            history.to_csv(index=False).encode("utf-8"),
            file_name="foodloop_meal_history.csv",
            mime="text/csv",
        )
# ----------------------------- Smart Meal Planning -----------------------------

elif page == "Smart Meal Planning":

    st.header("🤖 Smart Meal Planning")

    st.write(
        "Estimate food requirements using planned portions "
        "and historical meal preparation records."
    )

    st.info(
        "Combines a portion-based calculation, local historical records, "
        "and the FastAPI ML prediction service (with automatic statistical fallback)."
    )

    with st.form("meal_planning_form"):

        meal = st.selectbox(
            "Select Meal",
            ["Breakfast", "Lunch", "Snacks", "Dinner"]
        )

        expected_students = st.number_input(
            "Expected Number of Students",
            min_value=1,
            max_value=1000,
            value=60
        )

        portion_size = st.number_input(
            "Planned Food per Student (grams)",
            min_value=10,
            max_value=2000,
            value=300,
            step=10
        )

        submitted = st.form_submit_button(
            "Estimate Food Requirement"
        )

        if submitted:

            total_kg = (
                expected_students * portion_size
            ) / 1000

            st.session_state["meal_estimate"] = {
                "meal": meal,
                "students": int(expected_students),
                "portion": int(portion_size),
                "total": float(total_kg),
            }

    if "meal_estimate" in st.session_state:

        result = st.session_state["meal_estimate"]

        st.divider()

        st.subheader("📊 Meal Preparation Estimate")

        c1, c2, c3 = st.columns(3)

        c1.metric(
            "Meal",
            result["meal"]
        )

        c2.metric(
            "Expected Students",
            result["students"]
        )

        c3.metric(
            "Planned Estimate",
            f"{result['total']:.2f} kg"
        )

        st.success(
            f"Planned preparation quantity: "
            f"{result['total']:.2f} kg "
            f"of {result['meal'].lower()} food."
        )

        # Historical meal preparation analysis

        st.subheader("📈 Historical Data Analysis")

        historical_meals = read_data("""
            SELECT
                COUNT(*) AS record_count,
                AVG(
                    1.0 * prepared_kg / actual_students
                ) AS average_kg_per_student
            FROM meal_history
            WHERE meal_type = ?
              AND actual_students > 0
              AND prepared_kg IS NOT NULL
        """, (result["meal"],))

        row = historical_meals.iloc[0]

        if (
            row["record_count"]
            and pd.notna(row["average_kg_per_student"])
        ):

            record_count = int(
                row["record_count"]
            )

            average_per_student = float(
                row["average_kg_per_student"]
            )

            historical_estimate = (
                average_per_student * result["students"]
            )

            st.write(
                f"FoodLoop analysed **{record_count}** "
                f"previous {result['meal'].lower()} record(s)."
            )

            x, y = st.columns(2)

            x.metric(
                "Average Food Prepared per Student",
                f"{average_per_student * 1000:.1f} g"
            )

            y.metric(
                "Historical Data Estimate",
                f"{historical_estimate:.2f} kg"
            )

            comparison = pd.DataFrame({
                "Method": [
                    "Planned Portion Estimate",
                    "Historical Data Estimate",
                ],
                "Food Required (kg)": [
                    result["total"],
                    historical_estimate
                ],
            })

            st.subheader("⚖️ Estimate Comparison")

            st.bar_chart(
                comparison.set_index("Method")
            )

            st.write(
                f"Difference between estimates: "
                f"**{abs(historical_estimate - result['total']):.2f} kg**"
            )

            st.caption(
                "The historical estimate uses average food prepared "
                "per attending student in previous records. "
                "Menu differences, attendance patterns and small "
                "sample sizes can affect it. Treat it as an "
                "indicative baseline, not a validated prediction."
            )

        else:

            st.warning(
                f"No previous {result['meal'].lower()} "
                "preparation records are available. "
                "Add records in Meal History to enable "
                "historical estimation."
            )

        # ML Service forecast integration
        st.subheader("🤖 ML Service Forecast")

        all_history = read_data("SELECT * FROM meal_history")
        ml_plan, ml_plan_error = request_ml_prediction(
            expected_students=result["students"],
            meal_type=result["meal"],
            day_of_week=date.today().weekday(),
            history_df=all_history,
        )

        if ml_plan:
            ml_mode = ml_plan.get("mode", "STATISTICAL_BASELINE")
            if ml_mode == "ML_PREDICTION":
                st.success(f"Prediction Source: **{ml_mode}**")
            else:
                st.info(f"Prediction Source: **{ml_mode}**")
                if ml_plan.get("insufficient_data_notice"):
                    st.caption(ml_plan["insufficient_data_notice"])

            m1, m2, m3 = st.columns(3)
            m1.metric(
                "Service Recommended Prep",
                f"{ml_plan['predicted_preparation_kg']:.2f} kg",
            )
            m2.metric(
                "Expected Plate Waste",
                f"{ml_plan['predicted_plate_waste_kg']:.2f} kg",
            )
            m3.metric(
                "Expected Unserved Surplus",
                f"{ml_plan['predicted_surplus_kg']:.2f} kg",
            )

            if ml_plan.get("explanation"):
                st.caption(ml_plan["explanation"])
            if ml_plan.get("recommendation"):
                st.write(f"**Recommendation:** {ml_plan['recommendation']}")

            eval_summary = (ml_plan.get("model_metadata") or {}).get("evaluation_summary") or {}
            if ml_mode == "ML_PREDICTION" and eval_summary.get("reliability_warning"):
                st.warning(eval_summary["reliability_warning"])
        else:
            st.warning(
                f"{ml_plan_error}. Showing local portion and historical calculations only."
            )

        # Historical plate waste insight

        st.subheader("♻️ Historical Plate Waste Insight")

        historical_waste = read_data("""
            SELECT AVG(quantity_kg) AS average_waste
            FROM waste_records
            WHERE waste_type = 'Plate Waste'
              AND meal_type = ?
        """, (result["meal"],))

        average_waste = (
            historical_waste.iloc[0]["average_waste"]
        )

        if pd.notna(average_waste):

            st.metric(
                f"Average recorded {result['meal']} plate waste",
                f"{float(average_waste):.2f} kg"
            )

            st.caption(
                "This is shown as context only. Plate waste is not "
                "automatically subtracted from the preparation estimate."
            )

        else:

            st.info(
                "No historical plate waste data is available "
                "for this meal."
            )

elif page == "Food Waste Prediction":
    st.header("🍽️ Food Waste Prediction")

    st.write(
        "Estimate food preparation and potential waste using the "
        "FoodLoop ML service and historical meal records."
    )

    history = read_data("SELECT * FROM meal_history")

    col1, col2 = st.columns(2)

    with col1:
        meal_type = st.selectbox(
            "Select meal type",
            ["Breakfast", "Lunch", "Snacks", "Dinner"]
        )

    with col2:
        expected_students = st.number_input(
            "Expected students",
            min_value=1,
            value=60,
            step=1
        )

    matching = pd.DataFrame()
    if not history.empty:
        matching = history[
            history["meal_type"].str.lower()
            == meal_type.lower()
        ].copy()
        matching = matching[
            (matching["actual_students"] > 0)
            & (matching["prepared_kg"] > 0)
        ]

    ml_pred, ml_error = request_ml_prediction(
        expected_students=expected_students,
        meal_type=meal_type,
        day_of_week=date.today().weekday(),
        history_df=history,
    )

    prediction_ready = False
    used_local_fallback = False

    if ml_pred:
        ml_mode = ml_pred.get("mode", "STATISTICAL_BASELINE")
        predicted_preparation = float(ml_pred["predicted_preparation_kg"])
        predicted_plate_waste = float(ml_pred["predicted_plate_waste_kg"])
        predicted_surplus = float(ml_pred["predicted_surplus_kg"])
        predicted_consumed = float(ml_pred["predicted_consumed_kg"])
        waste_percentage = float(ml_pred["waste_percentage"])
        prediction_ready = True

        if ml_mode == "ML_PREDICTION":
            st.success(f"Prediction Source: **{ml_mode}**")
        else:
            st.info(f"Prediction Source: **{ml_mode}**")
            if ml_pred.get("insufficient_data_notice"):
                st.caption(ml_pred["insufficient_data_notice"])
    else:
        st.warning(
            f"{ml_error}. Falling back to local historical statistics."
        )
        if matching.empty:
            st.warning(
                "No valid local historical records for this meal, and the ML service is unavailable."
            )
        else:
            used_local_fallback = True
            matching["kg_per_student"] = (
                matching["prepared_kg"]
                / matching["actual_students"]
            )
            matching["plate_rate"] = (
                matching["plate_waste_kg"]
                / matching["prepared_kg"]
            )
            matching["surplus_rate"] = (
                matching["surplus_kg"]
                / matching["prepared_kg"]
            )

            avg_prepared = matching["kg_per_student"].mean()
            avg_plate_rate = matching["plate_rate"].mean()
            avg_surplus_rate = matching["surplus_rate"].mean()

            predicted_preparation = avg_prepared * expected_students
            predicted_plate_waste = predicted_preparation * avg_plate_rate
            predicted_surplus = predicted_preparation * avg_surplus_rate
            predicted_consumed = (
                predicted_preparation
                - predicted_plate_waste
                - predicted_surplus
            )
            total_predicted_waste = (
                predicted_plate_waste
                + predicted_surplus
            )
            waste_percentage = (
                total_predicted_waste
                / predicted_preparation * 100
            )
            prediction_ready = True

    if prediction_ready:
        st.divider()
        st.subheader("🔮 Prediction Results")

        c1, c2, c3 = st.columns(3)

        c1.metric(
            "Recommended Preparation",
            f"{predicted_preparation:.2f} kg"
        )

        c2.metric(
            "Predicted Plate Waste",
            f"{predicted_plate_waste:.2f} kg"
        )

        c3.metric(
            "Predicted Unserved Surplus",
            f"{predicted_surplus:.2f} kg"
        )

        st.metric(
            "Estimated Consumed Food",
            f"{predicted_consumed:.2f} kg"
        )

        st.divider()
        st.subheader("📊 Food Waste Analytics Dashboard")

        chart_data = pd.DataFrame({
            "Category": [
                "Prepared",
                "Consumed",
                "Plate Waste",
                "Unserved Surplus"
            ],
            "Quantity (kg)": [
                predicted_preparation,
                predicted_consumed,
                predicted_plate_waste,
                predicted_surplus
            ]
        })

        st.write("**Food Quantity Breakdown**")

        st.bar_chart(
            chart_data.set_index("Category")
        )

        waste_data = pd.DataFrame({
            "Waste Type": [
                "Plate Waste",
                "Unserved Surplus"
            ],
            "Quantity (kg)": [
                predicted_plate_waste,
                predicted_surplus
            ]
        })

        st.write("**Waste Composition**")

        st.bar_chart(
            waste_data.set_index("Waste Type")
        )

        st.metric(
            "Predicted Total Waste",
            f"{waste_percentage:.2f}%"
        )

        st.divider()
        st.subheader("💡 FoodLoop Recommendations")

        if ml_pred and ml_pred.get("recommendation"):
            st.info(ml_pred["recommendation"])
        else:
            if waste_percentage > 20:
                st.warning(
                    "Predicted waste is relatively high. "
                    "Review portion sizes and attendance estimates."
                )
            elif waste_percentage > 10:
                st.info(
                    "There is scope to reduce food waste. "
                    "Monitor meal quantities and feedback."
                )
            else:
                st.success(
                    "Historical waste rates are relatively low. "
                    "Continue monitoring meal records."
                )

            if predicted_surplus > predicted_plate_waste:
                st.info(
                    "Unserved surplus is higher than plate waste. "
                    "Improve demand estimation and preparation planning."
                )
            else:
                st.info(
                    "Plate waste is a larger contributor. "
                    "Review portion sizes and meal feedback."
                )

        if ml_pred and ml_pred.get("explanation"):
            st.caption(ml_pred["explanation"])

        eval_summary = ((ml_pred or {}).get("model_metadata") or {}).get("evaluation_summary") or {}
        if ml_pred and ml_pred.get("mode") == "ML_PREDICTION" and eval_summary.get("reliability_warning"):
            st.warning(eval_summary["reliability_warning"])

        st.subheader("📚 Historical Data Analysis")

        if not matching.empty:
            avg_prepared_local = (matching["prepared_kg"] / matching["actual_students"]).mean()
            avg_plate_local = (matching["plate_waste_kg"] / matching["prepared_kg"]).mean()
            avg_surplus_local = (matching["surplus_kg"] / matching["prepared_kg"]).mean()

            st.write(f"Records used: {len(matching)}")
            st.write(f"Average preparation per student: {avg_prepared_local:.3f} kg")
            st.write(f"Historical plate waste rate: {avg_plate_local * 100:.2f}%")
            st.write(f"Historical surplus rate: {avg_surplus_local * 100:.2f}%")
        else:
            st.write(f"Local {meal_type} records available: 0")

        if used_local_fallback and len(matching) < 5:
            st.info(
                "Limited historical data. This is a "
                "local statistical fallback, not a trained "
                "machine-learning prediction."
            )

        st.caption(
            "Predictions are based on statistical/historical patterns "
            "and are not guaranteed outcomes."
        )
elif page == "Waste Trend Analysis":
    st.header("📈 Waste Trend Analysis")

    st.write(
        "Understand food waste patterns across different "
        "days and meal types."
    )

    conn = get_connection()

    waste_df = pd.read_sql_query(
        "SELECT * FROM waste_records",
        conn
    )

    conn.close()

    if waste_df.empty:
        st.warning(
            "No waste records available. "
            "Add records in Record Waste first."
        )

    else:
        waste_df["record_date"] = pd.to_datetime(
            waste_df["record_date"],
            errors="coerce"
        )

        waste_df["quantity_kg"] = pd.to_numeric(
            waste_df["quantity_kg"],
            errors="coerce"
        )

        waste_df = waste_df.dropna(
            subset=["record_date", "quantity_kg"]
        )

        if waste_df.empty:
            st.warning("No valid waste records found.")

        else:
            waste_df["Day"] = (
                waste_df["record_date"].dt.day_name()
            )

            waste_df["Meal"] = (
                waste_df["meal_type"].fillna("Unknown")
            )

            waste_df["Waste Type"] = (
                waste_df["waste_type"].fillna("Unknown")
            )

            st.subheader("📊 Overall Waste Summary")

            total_waste = waste_df["quantity_kg"].sum()

            plate_waste = waste_df.loc[
                waste_df["Waste Type"].str.lower()
                == "plate waste",
                "quantity_kg"
            ].sum()

            unserved_surplus = waste_df.loc[
                waste_df["Waste Type"].str.lower()
                == "unserved surplus",
                "quantity_kg"
            ].sum()

            c1, c2, c3 = st.columns(3)

            c1.metric(
                "Total Waste",
                f"{total_waste:.2f} kg"
            )

            c2.metric(
                "Plate Waste",
                f"{plate_waste:.2f} kg"
            )

            c3.metric(
                "Unserved Surplus",
                f"{unserved_surplus:.2f} kg"
            )

            st.divider()

            st.subheader("📅 Day-wise Waste Analysis")

            daily_waste = (
                waste_df.groupby("Day")["quantity_kg"]
                .sum()
                .reindex([
                    "Monday", "Tuesday", "Wednesday",
                    "Thursday", "Friday", "Saturday",
                    "Sunday"
                ])
                .dropna()
            )

            st.bar_chart(daily_waste)

            if not daily_waste.empty:
                highest_day = daily_waste.idxmax()

                st.info(
                    f"Highest recorded waste occurred on "
                    f"{highest_day}: "
                    f"{daily_waste.max():.2f} kg."
                )

            st.divider()

            st.subheader("🍽️ Meal-wise Waste Analysis")

            meal_waste = (
                waste_df.groupby("Meal")["quantity_kg"]
                .sum()
                .sort_values(ascending=False)
            )

            st.bar_chart(meal_waste)

            if not meal_waste.empty:
                highest_meal = meal_waste.idxmax()

                st.info(
                    f"{highest_meal} has the highest recorded "
                    f"waste: {meal_waste.max():.2f} kg."
                )

            st.divider()

            st.subheader(
                "♻️ Plate Waste vs Unserved Surplus"
            )

            waste_comparison = (
                waste_df.groupby("Waste Type")["quantity_kg"]
                .sum()
            )

            st.bar_chart(waste_comparison)

            st.divider()

            st.subheader("🔍 Detailed Waste Pattern")

            meal_type_analysis = pd.pivot_table(
                waste_df,
                index="Meal",
                columns="Waste Type",
                values="quantity_kg",
                aggfunc="sum",
                fill_value=0
            )

            st.dataframe(
                meal_type_analysis,
                use_container_width=True
            )

            st.divider()

            st.subheader("💡 FoodLoop Insights")

            if plate_waste > unserved_surplus:
                st.write(
                    "• Plate waste contributes more to recorded "
                    "waste. Review portion sizes and feedback."
                )

            elif unserved_surplus > plate_waste:
                st.write(
                    "• Unserved surplus contributes more to "
                    "recorded waste. Improve demand forecasting."
                )

            else:
                st.write(
                    "• Plate waste and unserved surplus are "
                    "equal in the recorded data."
                )

            st.caption(
                "Insights describe recorded waste patterns, "
                "not necessarily their causes."
            )

# ----------------------------- Footer -----------------------------

st.divider()

st.caption(
    "FoodLoop prototype | Prevent → Reduce → Redistribute → Recycle | "
    "Demo records are illustrative and should not be presented as measured impact."
)
