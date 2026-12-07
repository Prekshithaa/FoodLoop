# FoodLoop AI — Phase 1: ML Reliability and Data Integrity

**Date:** 2026-11-29
**Scope:** `ml-service/` (training, evaluation, prediction, API metadata, and test isolation)

---

## 1. Previous Problems

1. **Test Pollution of Production Artifacts & Broken Baseline Test**
   - `ml-service/tests/test_ml.py` called `train_model_endpoint()`, which wrote directly to `ml-service/app/model_artifacts.pkl` (`MODEL_STORAGE_PATH`).
   - As a result, a test-trained `RandomForestRegressor` (trained on 2026-11-24 using 20 synthetic `Lunch` records from `test_train_and_predict_workflow`) persisted on disk as the active production model.
   - Subsequent test runs failed `test_predict_insufficient_data_baseline` because `predict_demand()` loaded the persisted test artifact and returned `ML_PREDICTION` instead of `STATISTICAL_BASELINE`.

2. **Test-Trained Model Served as Production**
   - `foodloop.db` currently holds only 1 `meal_history` record (`Breakfast`, 2026-11-16), which is below the 5-record minimum threshold for ML training.
   - Despite insufficient real-world historical data, `predict_demand()` and `/api/ml/model-info` served the 20-sample synthetic test artifact (`model_artifacts.pkl`) for all requests, and `predict_demand()` also fell back to its `meal_baselines` dictionary if `trained` were `False`.

3. **Flawed Training Evaluation Methodology**
   - **In-sample resubstitution leakage:** `plate_model` and `surplus_model` were always evaluated on the training data itself (`X`), and `prep_model` fell back to training-set resubstitution whenever `n_samples < 10`.
   - **Train/eval configuration mismatch:** For `n_samples >= 15`, cross-validation used `RandomForestRegressor(n_estimators=30)` with unrestricted `max_depth`, whereas the final saved model used `RandomForestRegressor(n_estimators=50, max_depth=6)`.
   - **No chronological validation:** Cross-validation used `KFold(..., shuffle=True)` only, mixing future and past dates on time-ordered meal history.
   - **Missing reliability warnings:** Small datasets (5–29 samples) returned regression metrics without indicating that small-sample evaluation is preliminary/unreliable.

---

## 2. Changes Made

1. **Test Isolation (`ml-service/tests/test_ml.py`)**
   - Added an `autouse=True` pytest fixture (`isolate_model_storage`) using `tmp_path` and `monkeypatch` to redirect `app.training.MODEL_STORAGE_PATH` to a temporary per-test path.
   - Tests no longer read from or overwrite `ml-service/app/model_artifacts.pkl` and execute independently of any persisted artifact.
   - Added regression tests covering test-artifact rejection, small-dataset out-of-fold evaluation + reliability flags, and non-chronological `KFold` fallback.

2. **Handling the Existing Test-Trained Artifact (`ml-service/app/model_artifacts.pkl`, `prediction.py`, `main.py`)**
   - Backed up the original test-trained artifact byte-for-byte to `ml-service/app/model_artifacts.test_backup.pkl` (306,077 bytes; preserved unmodified).
   - Updated `ml-service/app/model_artifacts.pkl` status to `trained: False`, `is_test_artifact: True`, `status: "invalidated_test_artifact"`, and cleared `meal_baselines: {}`.
   - Added `is_production_model_active()` in `ml-service/app/training.py` and enforced it in both `predict_demand()` (`ml-service/app/prediction.py`) and `get_model_info()` (`ml-service/app/main.py`).
   - Updated `predict_demand()` so invalidated/test artifacts are also excluded from `meal_baselines` fallback, ensuring requests cleanly use the transparent `STATISTICAL_BASELINE` (weighted request history if supplied, otherwise standard institutional nutritional baselines).

3. **Training and Evaluation Fixes (`ml-service/app/training.py`)**
   - Added `_build_model(n_samples)` so every cross-validation fold and the final full-dataset fit use identical model classes and hyperparameters (`LinearRegression` for `5 <= n < 15`; `RandomForestRegressor(n_estimators=50, random_state=42, max_depth=6)` for `n >= 15`).
   - Implemented `_evaluate_targets_oof()` to evaluate **all three targets** (`preparation`, `plate_waste`, `surplus`) strictly out-of-fold — never on samples used to fit the evaluated fold model.
   - When valid chronological `meal_date` values spanning at least 2 distinct dates are present, records are sorted chronologically and evaluated with walk-forward `TimeSeriesSplit` as the primary `metrics`, alongside `KFold` out-of-fold metrics in `evaluation_summary`. When dates are absent or identical, evaluation falls back to `KFold` out-of-fold across all three targets.
   - Added `_assess_reliability()` flagging datasets `< 15` samples (or `< 10` evaluation points) as `UNRELIABLE_SMALL_SAMPLE` (`is_reliable: False`) and `< 30` samples as `LIMITED_SAMPLE` (`is_reliable: False`).
   - Updated `meal_baselines` and request-level statistical baseline calculations to use weighted totals (`sum(prepared_kg) / sum(actual_students)`) rather than unweighted mean-of-ratios.

---

## 3. Test Results

Command executed from `ml-service/`:

```powershell
..\.venv\Scripts\python.exe -m pytest -v
```

Result: **8 passed in 7.89s**

| Test Case | Outcome |
| :--- | :--- |
| `tests/test_ml.py::test_health_check` | PASSED |
| `tests/test_ml.py::test_predict_insufficient_data_baseline` | PASSED |
| `tests/test_ml.py::test_train_insufficient_records` | PASSED |
| `tests/test_ml.py::test_train_and_predict_workflow` | PASSED |
| `tests/test_ml.py::test_preprocessing_and_evaluation` | PASSED |
| `tests/test_ml.py::test_test_artifact_not_served_as_production` | PASSED |
| `tests/test_ml.py::test_small_dataset_oof_evaluation_and_reliability` | PASSED |
| `tests/test_ml.py::test_non_chronological_records_use_kfold_oof` | PASSED |

Post-test verification against the production artifact path confirmed:
- `ml-service/app/model_artifacts.test_backup.pkl` remains intact (306,077 bytes).
- `ml-service/app/model_artifacts.pkl` remains `{'trained': False, 'is_test_artifact': True, 'status': 'invalidated_test_artifact'}`.
- `GET /api/ml/model-info` returns `trained: False`.
- `POST /api/ml/predict-demand` returns `mode: "STATISTICAL_BASELINE"` and `is_trained_model: False`.

---

## 4. Evaluation Methodology

1. **Data Cleaning & Chronological Ordering:** `clean_meal_records()` validates positive `actual_students` and `prepared_kg`, fills missing waste values with `0.0`, and computes `consumed_kg` clipped to `>= 0`. If `meal_date` is present and spans `>= 2` unique dates without missing values, records are sorted chronologically (`mergesort`) before splitting.
2. **Walk-Forward Out-of-Sample Evaluation (Dated Data):** `TimeSeriesSplit(n_splits=min(5, max(2, n_samples // 4)))` trains on past observations and evaluates strictly on future windows for all three targets (`preparation`, `plate_waste`, `surplus`).
3. **K-Fold Out-of-Fold Evaluation:** `KFold(n_splits=min(5, n_samples), shuffle=True, random_state=42)` generates full out-of-fold predictions for all three targets (used as secondary reference when chronological dates exist, and primary when dates are unavailable).
4. **Metrics (`ml-service/app/evaluation.py`):** Concatenated out-of-fold predictions are scored with `mean_absolute_error`, `root_mean_squared_error`, and variance-guarded `r2_score`.
5. **Final Fit:** After evaluation completes, final production models are fit on all valid samples using the identical `_build_model(n_samples)` configuration.

---

## 5. Remaining Limitations (Out of Phase 1 Scope)

- **Ex-post `attendance_ratio` feature skew:** `preprocessing.py` computes `attendance_ratio = actual_students / expected_students` during training, while `prediction.py` hardcodes `attendance_ratio = 0.95` at inference time.
- **Ordinal encoding of `meal_type` & `day_of_week`:** `meal_type` (`0..3`) and `day_of_week` (`0..6`) are ordinally/linearly encoded, which is suboptimal for `LinearRegression` on small datasets.
- **Global single-file model storage:** `model_artifacts.pkl` is shared globally rather than namespaced per food provider.
- **Insufficient real-world training data:** `foodloop.db` currently contains only 1 `meal_history` record; ML regression remains inactive until real historical meal records are collected.
- **Unconnected integrations & minor runtime warning:** `app.py` does not call `ml-service`, `server/` has unmounted ML routes and a JS/Python `dayOfWeek` index mismatch (`0=Sun` vs `0=Mon` in `mlClientService.ts`), and `preprocessing.py:118` emits a `Pandas4Warning` for evaluating `.dt.dayofweek` eagerly inside `getattr(...)`.
