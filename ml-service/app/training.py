"""
Model training pipeline for FoodLoop ML Service.
"""
import os
import joblib
from datetime import datetime
from typing import List, Dict, Any, Tuple
import numpy as np
from sklearn.linear_model import LinearRegression
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import KFold, TimeSeriesSplit

from app.preprocessing import (
    clean_meal_records,
    engineer_features,
    extract_feature_matrix,
)
from app.evaluation import evaluate_predictions

MODEL_STORAGE_PATH = os.path.join(os.path.dirname(__file__), "model_artifacts.pkl")
MIN_TRAINING_SAMPLES = 5
MIN_RF_SAMPLES = 15
MIN_RELIABLE_SAMPLES = 30


def _build_model(n_samples: int) -> Tuple[Any, str]:
    """Return a fresh estimator and its display name using consistent hyperparameters."""
    if n_samples >= MIN_RF_SAMPLES:
        return (
            RandomForestRegressor(n_estimators=50, random_state=42, max_depth=6),
            "RandomForestRegressor",
        )
    return LinearRegression(), "LinearRegression"


def _evaluate_targets_oof(
    X: np.ndarray,
    targets: Dict[str, np.ndarray],
    splitter: Any,
    n_samples: int,
) -> Tuple[Dict[str, Dict[str, float]], int]:
    """
    Compute strictly out-of-fold evaluation metrics for all regression targets
    using the exact same model configuration as final training.
    """
    y_true_oof: Dict[str, List[np.ndarray]] = {name: [] for name in targets}
    y_pred_oof: Dict[str, List[np.ndarray]] = {name: [] for name in targets}

    for train_idx, val_idx in splitter.split(X):
        X_train, X_val = X[train_idx], X[val_idx]
        for name, y in targets.items():
            fold_model, _ = _build_model(n_samples)
            fold_model.fit(X_train, y[train_idx])
            y_true_oof[name].append(y[val_idx])
            y_pred_oof[name].append(fold_model.predict(X_val))

    metrics: Dict[str, Dict[str, float]] = {}
    eval_sample_count = 0
    for name in targets:
        y_true_all = np.concatenate(y_true_oof[name])
        y_pred_all = np.concatenate(y_pred_oof[name])
        eval_sample_count = len(y_true_all)
        metrics[name] = evaluate_predictions(y_true_all, y_pred_all)

    return metrics, eval_sample_count


def _assess_reliability(n_samples: int, eval_sample_count: int) -> Dict[str, Any]:
    """Classify whether sample count and out-of-fold coverage support reliable metrics."""
    if n_samples < MIN_RF_SAMPLES or eval_sample_count < 10:
        return {
            "is_reliable": False,
            "reliability_status": "UNRELIABLE_SMALL_SAMPLE",
            "recommended_min_samples": MIN_RELIABLE_SAMPLES,
            "reliability_warning": (
                f"Only {n_samples} training samples ({eval_sample_count} out-of-fold evaluation points). "
                "Metrics are highly variable and should not be treated as reliable production performance."
            ),
        }
    if n_samples < MIN_RELIABLE_SAMPLES:
        return {
            "is_reliable": False,
            "reliability_status": "LIMITED_SAMPLE",
            "recommended_min_samples": MIN_RELIABLE_SAMPLES,
            "reliability_warning": (
                f"Trained on {n_samples} samples (fewer than {MIN_RELIABLE_SAMPLES} recommended). "
                "Performance estimates across meal types and days of the week remain preliminary."
            ),
        }
    return {
        "is_reliable": True,
        "reliability_status": "SUFFICIENT_SAMPLE",
        "recommended_min_samples": MIN_RELIABLE_SAMPLES,
        "reliability_warning": None,
    }


def train_models(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Trains regression models for food demand and waste prediction from historical meal records.
    Evaluates all three targets strictly out-of-fold using chronological TimeSeriesSplit when
    valid dates are available (plus KFold CV for reference), never evaluating on training samples.
    """
    cleaned_df = clean_meal_records(records)

    if cleaned_df.empty or len(cleaned_df) < MIN_TRAINING_SAMPLES:
        return {
            "success": False,
            "message": f"Insufficient data for training. At least {MIN_TRAINING_SAMPLES} valid records required, received {len(cleaned_df)}.",
            "sample_count": len(cleaned_df),
            "trained": False,
        }

    engineered_df = engineer_features(cleaned_df)

    has_chronological_dates = (
        "meal_date" in engineered_df.columns
        and bool(engineered_df["meal_date"].notna().all())
        and int(engineered_df["meal_date"].nunique()) >= 2
    )
    if has_chronological_dates:
        engineered_df = engineered_df.sort_values("meal_date", kind="mergesort").reset_index(drop=True)

    X, y_prep, y_plate, y_surplus = extract_feature_matrix(engineered_df)
    n_samples = len(X)
    targets = {
        "preparation": y_prep,
        "plate_waste": y_plate,
        "surplus": y_surplus,
    }

    # Out-of-fold KFold evaluation across all targets (no resubstitution)
    kfold_splitter = KFold(n_splits=min(5, n_samples), shuffle=True, random_state=42)
    kfold_metrics, kfold_eval_count = _evaluate_targets_oof(X, targets, kfold_splitter, n_samples)

    # Chronological TimeSeriesSplit evaluation when dated history spans multiple dates
    if has_chronological_dates:
        ts_splits = min(5, max(2, n_samples // 4))
        ts_splitter = TimeSeriesSplit(n_splits=ts_splits)
        primary_metrics, eval_sample_count = _evaluate_targets_oof(X, targets, ts_splitter, n_samples)
        evaluation_method = f"TimeSeriesSplit(n_splits={ts_splits})"
        chronological_metrics = primary_metrics
    else:
        primary_metrics = kfold_metrics
        eval_sample_count = kfold_eval_count
        evaluation_method = f"KFold(n_splits={min(5, n_samples)}, shuffle=True)"
        chronological_metrics = None

    reliability = _assess_reliability(n_samples, eval_sample_count)
    evaluation_summary = {
        "primary_method": evaluation_method,
        "chronological_available": has_chronological_dates,
        "eval_sample_count": eval_sample_count,
        "kfold_metrics": kfold_metrics,
        "chronological_metrics": chronological_metrics,
        **reliability,
    }

    # Final fit on full dataset using identical model configuration
    prep_model, model_type = _build_model(n_samples)
    plate_model, _ = _build_model(n_samples)
    surplus_model, _ = _build_model(n_samples)

    prep_model.fit(X, y_prep)
    plate_model.fit(X, y_plate)
    surplus_model.fit(X, y_surplus)

    # Weighted average baseline metrics per meal type
    meal_baselines = {}
    for meal, group in engineered_df.groupby("meal_type"):
        total_actual = float(group["actual_students"].sum())
        total_prepared = float(group["prepared_kg"].sum())
        meal_baselines[meal] = {
            "avg_prep_per_student": total_prepared / total_actual if total_actual > 0 else float(group["prepared_per_student"].mean()),
            "avg_plate_rate": float(group["plate_waste_kg"].sum()) / total_prepared if total_prepared > 0 else float(group["plate_waste_rate"].mean()),
            "avg_surplus_rate": float(group["surplus_kg"].sum()) / total_prepared if total_prepared > 0 else float(group["surplus_rate"].mean()),
            "count": int(len(group)),
        }

    artifacts = {
        "trained": True,
        "is_test_artifact": False,
        "status": "trained",
        "artifact_version": 2,
        "prep_model": prep_model,
        "plate_model": plate_model,
        "surplus_model": surplus_model,
        "model_type": model_type,
        "trained_at": datetime.now().isoformat(),
        "sample_count": n_samples,
        "meal_baselines": meal_baselines,
        "metrics": primary_metrics,
        "evaluation_summary": evaluation_summary,
    }

    joblib.dump(artifacts, MODEL_STORAGE_PATH)

    return {
        "success": True,
        "message": f"Successfully trained {model_type} on {n_samples} records.",
        "trained": True,
        "model_type": model_type,
        "sample_count": n_samples,
        "trained_at": artifacts["trained_at"],
        "metrics": artifacts["metrics"],
        "evaluation_summary": evaluation_summary,
    }


def load_model_artifacts() -> Dict[str, Any]:
    """
    Loads saved model artifacts from disk if available.
    """
    if os.path.exists(MODEL_STORAGE_PATH):
        try:
            return joblib.load(MODEL_STORAGE_PATH)
        except Exception:
            return {}
    return {}


def is_production_model_active(artifacts: Dict[str, Any]) -> bool:
    """
    Returns True only when loaded artifacts represent a valid, non-test trained model.
    """
    return bool(
        artifacts
        and artifacts.get("trained") is True
        and not artifacts.get("is_test_artifact", False)
        and artifacts.get("status") != "invalidated_test_artifact"
        and artifacts.get("sample_count", 0) >= MIN_TRAINING_SAMPLES
    )
