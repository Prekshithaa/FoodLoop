"""
Evaluation metrics for FoodLoop ML models.
"""
from typing import Dict, Any
import numpy as np
from sklearn.metrics import mean_absolute_error, root_mean_squared_error, r2_score


def evaluate_predictions(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    """
    Computes MAE, RMSE, and R2 score for regression models.
    Handles edge cases with small or zero variances.
    """
    if len(y_true) == 0 or len(y_pred) == 0:
        return {"mae": 0.0, "rmse": 0.0, "r2": 0.0}

    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(root_mean_squared_error(y_true, y_pred))

    # Guard R2 score against zero variance in y_true
    if len(y_true) > 1 and np.var(y_true) > 1e-6:
        r2 = float(r2_score(y_true, y_pred))
    else:
        r2 = 1.0 if np.allclose(y_true, y_pred, atol=1e-2) else 0.0

    return {
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "r2": round(r2, 4),
    }
