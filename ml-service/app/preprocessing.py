"""
Data Preprocessing and Feature Engineering for FoodLoop ML Service.
"""
from typing import List, Dict, Any, Tuple
import pandas as pd
import numpy as np

MEAL_TYPE_MAP = {
    "breakfast": 0,
    "lunch": 1,
    "snacks": 2,
    "dinner": 3,
}

DAYS_OF_WEEK = [
    "monday", "tuesday", "wednesday", "thursday",
    "friday", "saturday", "sunday"
]


def clean_meal_records(records: List[Dict[str, Any]]) -> pd.DataFrame:
    """
    Cleans raw meal history records into a validated pandas DataFrame.
    Filters out invalid attendance and non-positive preparations.
    """
    if not records:
        return pd.DataFrame()

    df = pd.DataFrame(records)

    # Normalize column names
    column_mappings = {
        "mealDate": "meal_date",
        "mealType": "meal_type",
        "expectedStudents": "expected_students",
        "actualStudents": "actual_students",
        "preparedKg": "prepared_kg",
        "plateWasteKg": "plate_waste_kg",
        "surplusKg": "surplus_kg",
        "consumedKg": "consumed_kg",
    }
    df = df.rename(columns={k: v for k, v in column_mappings.items() if k in df.columns})

    # Required columns check
    required_cols = ["meal_type", "expected_students", "actual_students", "prepared_kg"]
    for col in required_cols:
        if col not in df.columns:
            return pd.DataFrame()

    # Numeric conversions
    numeric_cols = ["expected_students", "actual_students", "prepared_kg"]
    for col in ["plate_waste_kg", "surplus_kg", "consumed_kg"]:
        if col in df.columns:
            numeric_cols.append(col)

    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # Filter out invalid rows
    df = df.dropna(subset=required_cols)
    df = df[(df["actual_students"] > 0) & (df["prepared_kg"] > 0)]

    if df.empty:
        return pd.DataFrame()

    # Fill optional waste fields
    if "plate_waste_kg" not in df.columns:
        df["plate_waste_kg"] = 0.0
    else:
        df["plate_waste_kg"] = df["plate_waste_kg"].fillna(0.0)

    if "surplus_kg" not in df.columns:
        df["surplus_kg"] = 0.0
    else:
        df["surplus_kg"] = df["surplus_kg"].fillna(0.0)

    if "consumed_kg" not in df.columns:
        df["consumed_kg"] = df["prepared_kg"] - df["plate_waste_kg"] - df["surplus_kg"]
    else:
        df["consumed_kg"] = df["consumed_kg"].fillna(
            df["prepared_kg"] - df["plate_waste_kg"] - df["surplus_kg"]
        )

    # Ensure non-negative consumption
    df["consumed_kg"] = df["consumed_kg"].clip(lower=0.0)

    # Clean text columns
    df["meal_type"] = df["meal_type"].astype(str).str.strip().str.lower()

    return df


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Engineers predictive features from cleaned meal records.
    """
    if df.empty:
        return df

    res = df.copy()

    # Attendance ratio
    res["attendance_ratio"] = res["actual_students"] / res["expected_students"].clip(lower=1)
    res["attendance_ratio"] = res["attendance_ratio"].clip(0.1, 1.5)

    # Per-student metrics
    res["prepared_per_student"] = res["prepared_kg"] / res["actual_students"]
    res["consumed_per_student"] = res["consumed_kg"] / res["actual_students"]

    # Waste rates
    res["plate_waste_rate"] = (res["plate_waste_kg"] / res["prepared_kg"]).clip(0.0, 1.0)
    res["surplus_rate"] = (res["surplus_kg"] / res["prepared_kg"]).clip(0.0, 1.0)
    res["total_waste_rate"] = ((res["plate_waste_kg"] + res["surplus_kg"]) / res["prepared_kg"]).clip(0.0, 1.0)

    # Date-based features if meal_date is present
    if "meal_date" in res.columns:
        res["meal_date"] = pd.to_datetime(res["meal_date"], errors="coerce")
        res["day_of_week"] = getattr(res["meal_date"].dt, "day_of_week", res["meal_date"].dt.dayofweek).fillna(0).astype(int)
        res["is_weekend"] = res["day_of_week"].isin([5, 6]).astype(int)
    else:
        res["day_of_week"] = 0
        res["is_weekend"] = 0

    # Categorical meal type index
    res["meal_type_idx"] = res["meal_type"].map(MEAL_TYPE_MAP).fillna(1).astype(int)

    return res


def extract_feature_matrix(df: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Extracts feature matrix X and target vectors y_prep, y_plate, y_surplus for model training.
    Features: [expected_students, meal_type_idx, day_of_week, is_weekend, attendance_ratio]
    """
    features = [
        "expected_students",
        "meal_type_idx",
        "day_of_week",
        "is_weekend",
        "attendance_ratio",
    ]
    X = df[features].values.astype(np.float64)
    y_prep = df["prepared_kg"].values.astype(np.float64)
    y_plate = df["plate_waste_kg"].values.astype(np.float64)
    y_surplus = df["surplus_kg"].values.astype(np.float64)

    return X, y_prep, y_plate, y_surplus
