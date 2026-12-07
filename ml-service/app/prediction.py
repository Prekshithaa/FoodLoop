"""
Prediction logic for FoodLoop ML Service.
Provides ML regression predictions when trained models exist with sufficient data,
and transparent statistical baselines when data is insufficient.
"""
from typing import Dict, Any, List, Optional
import numpy as np

from app.preprocessing import MEAL_TYPE_MAP, clean_meal_records, engineer_features
from app.training import (
    MIN_TRAINING_SAMPLES,
    is_production_model_active,
    load_model_artifacts,
)

DEFAULT_NUTRITIONAL_PORTIONS_KG = {
    "breakfast": 0.300,
    "lunch": 0.450,
    "snacks": 0.200,
    "dinner": 0.450,
}

DEFAULT_WASTE_RATES = {
    "plate_waste_rate": 0.07,   # ~7% average plate waste in institutional settings
    "surplus_rate": 0.10,       # ~10% average buffer surplus
}

SUFFICIENT_DATA_THRESHOLD = MIN_TRAINING_SAMPLES


def predict_demand(
    expected_students: int,
    meal_type: str,
    day_of_week: int = 0,
    historical_records: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Predicts required preparation quantity, plate waste, surplus, and consumed food.
    Falls back gracefully to a transparent statistical baseline if no legitimate trained model exists.
    """
    meal_normalized = meal_type.strip().lower()
    artifacts = load_model_artifacts()

    # If dynamic historical records are supplied in the request, we can also compute ad-hoc statistics
    clean_history = clean_meal_records(historical_records or [])
    meal_matching_records = []
    if not clean_history.empty:
        meal_matching_records = clean_history[clean_history["meal_type"] == meal_normalized]

    num_historical_records = len(meal_matching_records)

    # 1. Check if a legitimate trained production model is available
    if is_production_model_active(artifacts):
        prep_model = artifacts["prep_model"]
        plate_model = artifacts["plate_model"]
        surplus_model = artifacts["surplus_model"]
        meal_idx = MEAL_TYPE_MAP.get(meal_normalized, 1)
        is_weekend = 1 if day_of_week in [5, 6] else 0
        attendance_ratio = 0.95  # Expected typical attendance ratio

        feature_vector = np.array([[expected_students, meal_idx, day_of_week, is_weekend, attendance_ratio]])

        pred_prep = float(max(1.0, prep_model.predict(feature_vector)[0]))
        pred_plate = float(max(0.0, plate_model.predict(feature_vector)[0]))
        pred_surplus = float(max(0.0, surplus_model.predict(feature_vector)[0]))

        # Ensure plate waste + surplus do not exceed preparation
        if pred_plate + pred_surplus > pred_prep:
            scale = (pred_prep * 0.9) / (pred_plate + pred_surplus)
            pred_plate *= scale
            pred_surplus *= scale

        pred_consumed = max(0.0, pred_prep - pred_plate - pred_surplus)
        total_waste = pred_plate + pred_surplus
        waste_percentage = (total_waste / pred_prep) * 100 if pred_prep > 0 else 0.0

        model_type = artifacts.get("model_type", "Trained ML Regressor")
        eval_summary = artifacts.get("evaluation_summary", {})
        explanation = (
            f"Prediction generated using a trained {model_type} trained on {artifacts.get('sample_count')} historical meals. "
            f"For {expected_students} expected attendees for {meal_type.title()}, the model projects {pred_prep:.2f} kg preparation, "
            f"yielding approximately {pred_consumed:.2f} kg consumed, {pred_plate:.2f} kg plate waste, and {pred_surplus:.2f} kg unserved surplus."
        )

        recommendation = generate_recommendations(waste_percentage, pred_surplus, pred_plate)

        return {
            "mode": "ML_PREDICTION",
            "is_trained_model": True,
            "expected_students": expected_students,
            "meal_type": meal_type.title(),
            "predicted_preparation_kg": round(pred_prep, 2),
            "predicted_consumed_kg": round(pred_consumed, 2),
            "predicted_plate_waste_kg": round(pred_plate, 2),
            "predicted_surplus_kg": round(pred_surplus, 2),
            "predicted_total_waste_kg": round(total_waste, 2),
            "waste_percentage": round(waste_percentage, 1),
            "explanation": explanation,
            "recommendation": recommendation,
            "model_metadata": {
                "model_type": model_type,
                "trained_at": artifacts.get("trained_at"),
                "sample_count": artifacts.get("sample_count"),
                "metrics": artifacts.get("metrics"),
                "evaluation_summary": eval_summary,
            },
        }

    # 2. Insufficient or inactive trained data: Use transparent statistical baseline
    valid_baseline_artifact = bool(
        artifacts
        and not artifacts.get("is_test_artifact", False)
        and artifacts.get("status") != "invalidated_test_artifact"
    )
    if len(meal_matching_records) > 0:
        # Use weighted ratio of totals across matching historical records
        total_actual = float(meal_matching_records["actual_students"].sum())
        total_prepared = float(meal_matching_records["prepared_kg"].sum())
        avg_prep_per_student = total_prepared / total_actual
        avg_plate_rate = float(meal_matching_records["plate_waste_kg"].sum()) / total_prepared
        avg_surplus_rate = float(meal_matching_records["surplus_kg"].sum()) / total_prepared
        data_source = f"{len(meal_matching_records)} historical {meal_type} record(s)"
    elif valid_baseline_artifact and meal_normalized in artifacts.get("meal_baselines", {}):
        baseline = artifacts["meal_baselines"][meal_normalized]
        avg_prep_per_student = baseline["avg_prep_per_student"]
        avg_plate_rate = baseline["avg_plate_rate"]
        avg_surplus_rate = baseline["avg_surplus_rate"]
        data_source = f"{baseline['count']} recorded meals in baseline"
    else:
        # Transparent nutritional baseline standard
        avg_prep_per_student = DEFAULT_NUTRITIONAL_PORTIONS_KG.get(meal_normalized, 0.400)
        avg_plate_rate = DEFAULT_WASTE_RATES["plate_waste_rate"]
        avg_surplus_rate = DEFAULT_WASTE_RATES["surplus_rate"]
        data_source = "standard institutional nutritional portion baseline (insufficient historical data)"

    pred_prep = expected_students * avg_prep_per_student
    pred_plate = pred_prep * avg_plate_rate
    pred_surplus = pred_prep * avg_surplus_rate
    pred_consumed = max(0.0, pred_prep - pred_plate - pred_surplus)
    total_waste = pred_plate + pred_surplus
    waste_percentage = (total_waste / pred_prep) * 100 if pred_prep > 0 else 0.0

    explanation = (
        f"Transparent Statistical Baseline: Model training requires at least {SUFFICIENT_DATA_THRESHOLD} records. "
        f"Based on {data_source}, an average portion of {avg_prep_per_student * 1000:.0f}g per student is recommended. "
        f"With {expected_students} attendees, this yields {pred_prep:.2f} kg preparation with an estimated "
        f"{avg_plate_rate * 100:.1f}% plate waste and {avg_surplus_rate * 100:.1f}% unserved surplus."
    )

    recommendation = generate_recommendations(waste_percentage, pred_surplus, pred_plate)

    return {
        "mode": "STATISTICAL_BASELINE",
        "is_trained_model": False,
        "insufficient_data_notice": (
            f"Fewer than {SUFFICIENT_DATA_THRESHOLD} records available for {meal_type.title()}. "
            "Displaying transparent statistical baseline until additional meal history is logged."
        ),
        "expected_students": expected_students,
        "meal_type": meal_type.title(),
        "predicted_preparation_kg": round(pred_prep, 2),
        "predicted_consumed_kg": round(pred_consumed, 2),
        "predicted_plate_waste_kg": round(pred_plate, 2),
        "predicted_surplus_kg": round(pred_surplus, 2),
        "predicted_total_waste_kg": round(total_waste, 2),
        "waste_percentage": round(waste_percentage, 1),
        "explanation": explanation,
        "recommendation": recommendation,
        "model_metadata": {
            "model_type": "Statistical Baseline (Portion Averages)",
            "historical_records_count": num_historical_records,
            "threshold_required": SUFFICIENT_DATA_THRESHOLD,
        },
    }


def generate_recommendations(waste_percentage: float, surplus_kg: float, plate_waste_kg: float) -> str:
    """
    Generates actionable advice based on waste patterns.
    """
    notes = []
    if waste_percentage > 20:
        notes.append("High projected waste (>20%). Immediate menu review and attendance tracking recommended.")
    elif waste_percentage > 12:
        notes.append("Moderate projected waste. Fine-tune batch preparation timings.")
    else:
        notes.append("Low projected waste profile. Efficient operational baseline.")

    if surplus_kg > plate_waste_kg:
        notes.append("Unserved surplus dominates over plate waste: Consider cooking in 2-stage staggered batches rather than all at once.")
    else:
        notes.append("Plate waste exceeds surplus: Review student dish feedback and consider reducing individual serving portions.")

    return " | ".join(notes)
