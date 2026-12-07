"""
Direct unit and integration tests for FoodLoop ML Service.
"""
import os
import sys

# Ensure ml-service root is on python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import joblib
import pytest
import numpy as np

import app.training as training_module
from app.main import (
    health_check,
    get_model_info,
    predict_demand_endpoint,
    train_model_endpoint,
    PredictRequest,
    TrainRequest,
    MealHistoryRecord,
)
from app.preprocessing import clean_meal_records, engineer_features
from app.evaluation import evaluate_predictions
from app.prediction import predict_demand
from app.training import train_models


@pytest.fixture(autouse=True)
def isolate_model_storage(tmp_path, monkeypatch):
    """Ensure every test uses an isolated temporary artifact path instead of production model_artifacts.pkl."""
    temp_artifact_path = str(tmp_path / "model_artifacts.pkl")
    monkeypatch.setattr(training_module, "MODEL_STORAGE_PATH", temp_artifact_path)
    return temp_artifact_path


def test_health_check():
    res = health_check()
    assert res["status"] == "healthy"
    assert "FoodLoop" in res["service"]


def test_predict_insufficient_data_baseline():
    """Test that when insufficient data exists, baseline is returned transparently without claiming model is trained."""
    req = PredictRequest(
        expectedStudents=70,
        mealType="Lunch",
        dayOfWeek=2,
        historicalRecords=[],
    )
    data = predict_demand_endpoint(req)
    assert data["mode"] == "STATISTICAL_BASELINE"
    assert data["is_trained_model"] is False
    assert "insufficient_data_notice" in data
    assert data["predicted_preparation_kg"] > 0
    assert data["predicted_consumed_kg"] > 0
    assert data["predicted_plate_waste_kg"] >= 0
    assert data["predicted_surplus_kg"] >= 0
    assert data["waste_percentage"] >= 0


def test_train_insufficient_records():
    """Test training rejected when fewer than 5 records are provided."""
    few_records = [
        MealHistoryRecord(
            mealDate="2026-11-01",
            mealType="Breakfast",
            expectedStudents=50,
            actualStudents=45,
            preparedKg=15.0,
            plateWasteKg=1.0,
            surplusKg=1.5,
        )
    ]
    data = train_model_endpoint(TrainRequest(records=few_records))
    assert data["success"] is False
    assert data["trained"] is False
    assert "Insufficient data" in data["message"]


def test_train_and_predict_workflow():
    """Generate sample historical dataset, train models, and verify prediction endpoint."""
    records = []
    np.random.seed(42)
    for i in range(20):
        students = int(np.random.randint(40, 100))
        actual = int(students * np.random.uniform(0.85, 0.98))
        prep_kg = actual * 0.35 + np.random.normal(0, 0.5)
        plate_kg = prep_kg * 0.06 + np.random.normal(0, 0.1)
        surplus_kg = prep_kg * 0.08 + np.random.normal(0, 0.1)
        records.append(
            MealHistoryRecord(
                mealDate=f"2026-11-{i+1:02d}",
                mealType="Lunch",
                menu="Rice and Curry",
                expectedStudents=students,
                actualStudents=actual,
                preparedKg=round(float(prep_kg), 2),
                plateWasteKg=round(float(plate_kg), 2),
                surplusKg=round(float(surplus_kg), 2),
                consumedKg=round(float(prep_kg - plate_kg - surplus_kg), 2),
                notes="Test batch",
            )
        )

    # Train
    train_data = train_model_endpoint(TrainRequest(records=records))
    assert train_data["success"] is True
    assert train_data["trained"] is True
    assert "metrics" in train_data
    assert "preparation" in train_data["metrics"]
    assert "plate_waste" in train_data["metrics"]
    assert "surplus" in train_data["metrics"]
    assert train_data["evaluation_summary"]["chronological_available"] is True
    assert train_data["evaluation_summary"]["primary_method"].startswith("TimeSeriesSplit")
    assert train_data["evaluation_summary"]["is_reliable"] is False

    # Verify model info
    info = get_model_info()
    assert info["trained"] is True
    assert info["sample_count"] == 20

    # Predict
    predict_req = PredictRequest(
        expectedStudents=80,
        mealType="Lunch",
        dayOfWeek=3,
    )
    pred_data = predict_demand_endpoint(predict_req)
    assert pred_data["mode"] == "ML_PREDICTION"
    assert pred_data["is_trained_model"] is True
    assert pred_data["predicted_preparation_kg"] > 0
    assert pred_data["predicted_consumed_kg"] > 0
    assert "recommendation" in pred_data


def test_preprocessing_and_evaluation():
    raw = [
        {"mealType": "Dinner", "expectedStudents": 100, "actualStudents": 90, "preparedKg": 30.0, "plateWasteKg": 2.0, "surplusKg": 3.0},
        {"mealType": "Dinner", "expectedStudents": -5, "actualStudents": 0, "preparedKg": 0.0},  # invalid
    ]
    cleaned = clean_meal_records(raw)
    assert len(cleaned) == 1

    engineered = engineer_features(cleaned)
    assert "attendance_ratio" in engineered.columns
    assert "prepared_per_student" in engineered.columns

    eval_res = evaluate_predictions(np.array([10.0, 20.0, 30.0]), np.array([10.5, 19.8, 30.2]))
    assert eval_res["mae"] < 1.0
    assert eval_res["rmse"] < 1.0


def test_test_artifact_not_served_as_production(isolate_model_storage):
    """Artifacts flagged as test artifacts must never be served as production ML predictions."""
    fake_test_artifact = {
        "trained": True,
        "is_test_artifact": True,
        "status": "invalidated_test_artifact",
        "sample_count": 20,
        "meal_baselines": {
            "lunch": {
                "avg_prep_per_student": 0.99,
                "avg_plate_rate": 0.01,
                "avg_surplus_rate": 0.01,
                "count": 20,
            }
        },
    }
    joblib.dump(fake_test_artifact, isolate_model_storage)

    info = get_model_info()
    assert info["trained"] is False
    assert info["artifact_status"] == "invalidated_test_artifact"

    pred = predict_demand_endpoint(
        PredictRequest(expectedStudents=50, mealType="Lunch", dayOfWeek=1, historicalRecords=[])
    )
    assert pred["mode"] == "STATISTICAL_BASELINE"
    assert pred["is_trained_model"] is False


def test_small_dataset_oof_evaluation_and_reliability():
    """Small datasets (<15) should use LinearRegression with OOF evaluation across all targets and warn on reliability."""
    records = [
        MealHistoryRecord(
            mealDate=f"2026-11-{i+1:02d}",
            mealType="Breakfast",
            expectedStudents=50 + i * 5,
            actualStudents=45 + i * 5,
            preparedKg=15.0 + i * 1.5,
            plateWasteKg=1.0 + i * 0.1,
            surplusKg=1.2 + i * 0.1,
        )
        for i in range(7)
    ]

    result = train_model_endpoint(TrainRequest(records=records))
    assert result["success"] is True
    assert result["model_type"] == "LinearRegression"
    assert set(result["metrics"].keys()) == {"preparation", "plate_waste", "surplus"}
    summary = result["evaluation_summary"]
    assert summary["chronological_available"] is True
    assert summary["is_reliable"] is False
    assert summary["reliability_status"] == "UNRELIABLE_SMALL_SAMPLE"
    assert summary["kfold_metrics"] is not None


def test_non_chronological_records_use_kfold_oof():
    """When mealDate is absent, evaluation should fall back cleanly to KFold OOF for all 3 targets."""
    records = [
        MealHistoryRecord(
            mealType="Dinner",
            expectedStudents=60 + i * 4,
            actualStudents=55 + i * 3,
            preparedKg=22.0 + i * 1.2,
            plateWasteKg=1.5 + (i % 3) * 0.2,
            surplusKg=2.0 + (i % 2) * 0.3,
        )
        for i in range(10)
    ]

    result = train_model_endpoint(TrainRequest(records=records))
    assert result["success"] is True
    assert result["model_type"] == "LinearRegression"
    summary = result["evaluation_summary"]
    assert summary["chronological_available"] is False
    assert summary["primary_method"].startswith("KFold")
    assert summary["eval_sample_count"] == 10
    assert summary["is_reliable"] is False
    assert set(result["metrics"].keys()) == {"preparation", "plate_waste", "surplus"}
