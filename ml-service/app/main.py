"""
FastAPI Microservice for FoodLoop Machine Learning & Demand Prediction.
"""
from typing import List, Optional, Dict, Any
from datetime import datetime
import hmac
import os
from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.prediction import predict_demand
from app.training import (
    MIN_TRAINING_SAMPLES,
    is_production_model_active,
    load_model_artifacts,
    train_models,
)
from app.evaluation import evaluate_predictions

app = FastAPI(
    title="FoodLoop ML Service",
    description="Machine learning and statistical demand/waste prediction service for the FoodLoop food redistribution platform.",
    version="1.0.0",
)

ML_SERVICE_API_KEY = os.getenv("ML_SERVICE_API_KEY", "")
if os.getenv("NODE_ENV") == "production" and not ML_SERVICE_API_KEY:
    raise RuntimeError("ML_SERVICE_API_KEY must be configured in production.")


def require_service_key(service_key: Optional[str] = Header(default=None, alias="X-FoodLoop-Service-Key")):
    # Local development can run without an internal service key. Production cannot.
    if not ML_SERVICE_API_KEY and os.getenv("NODE_ENV") != "production":
        return
    if not service_key or not hmac.compare_digest(service_key, ML_SERVICE_API_KEY):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Service authentication required.")

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    # Calls use a service key; browser cookies are not used by this API.
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class MealHistoryRecord(BaseModel):
    mealDate: Optional[str] = None
    mealType: str = Field(..., description="Breakfast, Lunch, Snacks, or Dinner")
    menu: Optional[str] = None
    expectedStudents: int = Field(..., gt=0)
    actualStudents: int = Field(..., gt=0)
    preparedKg: float = Field(..., gt=0)
    plateWasteKg: Optional[float] = 0.0
    surplusKg: Optional[float] = 0.0
    consumedKg: Optional[float] = None
    notes: Optional[str] = None


class PredictRequest(BaseModel):
    expectedStudents: int = Field(..., gt=0, description="Expected student attendance")
    mealType: str = Field(..., description="Meal type: Breakfast, Lunch, Snacks, or Dinner")
    dayOfWeek: Optional[int] = Field(0, ge=0, le=6, description="0=Monday, 6=Sunday")
    dishName: Optional[str] = None
    historicalRecords: Optional[List[MealHistoryRecord]] = None


class TrainRequest(BaseModel):
    records: List[MealHistoryRecord]


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "FoodLoop ML Service",
        "timestamp": datetime.now().isoformat(),
    }


@app.get("/api/ml/model-info", dependencies=[Depends(require_service_key)])
def get_model_info():
    """
    Returns current model status, version, and training metrics.
    """
    artifacts = load_model_artifacts()
    if not is_production_model_active(artifacts):
        if artifacts and (artifacts.get("is_test_artifact") or artifacts.get("status") == "invalidated_test_artifact"):
            return {
                "trained": False,
                "artifact_status": artifacts.get("status", "invalidated_test_artifact"),
                "message": "Previously saved test-trained artifact has been disabled. Using transparent statistical baseline until legitimate historical data is available.",
                "threshold_required": MIN_TRAINING_SAMPLES,
            }
        return {
            "trained": False,
            "message": "No machine learning model has been trained yet. Using transparent statistical baseline.",
            "threshold_required": MIN_TRAINING_SAMPLES,
        }

    return {
        "trained": True,
        "model_type": artifacts.get("model_type"),
        "trained_at": artifacts.get("trained_at"),
        "sample_count": artifacts.get("sample_count"),
        "metrics": artifacts.get("metrics"),
        "evaluation_summary": artifacts.get("evaluation_summary"),
        "meal_baselines": artifacts.get("meal_baselines"),
    }


@app.post("/api/ml/predict-demand", dependencies=[Depends(require_service_key)])
def predict_demand_endpoint(req: PredictRequest):
    """
    Predicts required preparation quantity and expected waste.
    """
    try:
        raw_history = [r.model_dump() for r in req.historicalRecords] if req.historicalRecords else []
        result = predict_demand(
            expected_students=req.expectedStudents,
            meal_type=req.mealType,
            day_of_week=req.dayOfWeek or 0,
            historical_records=raw_history,
        )
        return result
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error calculating prediction: {str(e)}",
        )


@app.post("/api/ml/train", dependencies=[Depends(require_service_key)])
def train_model_endpoint(req: TrainRequest):
    """
    Trains regression models using the provided historical meal dataset.
    """
    try:
        records_dicts = [r.model_dump() for r in req.records]
        result = train_models(records_dicts)
        return result
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Training error: {str(e)}",
        )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
