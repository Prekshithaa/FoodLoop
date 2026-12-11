# FoodLoop AI

FoodLoop is a college food waste management MVP. It helps a campus kitchen record what it prepares and what remains, collects student feedback, and lets recipient organizations request safe, unserved surplus. The demand planning page can use the FastAPI prediction service and labels statistical fallbacks explicitly.

## Problem

Campus kitchens often prepare meals without a useful record of attendance, leftovers, or student feedback. Food that could be redistributed may be discarded, while recipients have no clear way to request it. FoodLoop brings those records and workflows into one demonstrable application.

## Features

- Registration and login for STUDENT, FOOD_PROVIDER, and RECIPIENT_ORGANIZATION accounts, handled by the existing Node API. Passwords are bcrypt hashed by the API; Streamlit keeps an HTTP-only cookie session on its server side.
- Student meal feedback, personal feedback history, and a view of recorded meal waste.
- Provider meal history, attendance and waste entry, feedback review, surplus listings, and request review.
- Recipient surplus discovery, request submission, and account-specific request status.
- Food Waste Intelligence dashboard with six KPI cards, meal-wise analytics, historical trends, recommendations, labelled cost estimates, CSV export, and empty-data handling.
- FastAPI demand prediction with model reliability checks, invalid test-artifact protection, a clearly labelled statistical fallback, and offline handling.
- PostgreSQL Prisma API routes for authentication, feedback, meal history, waste, surplus requests, planning/ML, notifications, and provider analytics.

## Architecture

~~~mermaid
flowchart LR
    Browser[User browser]
    Streamlit[Streamlit app<br/>role UI and campus workflows]
    SQLite[(foodloop.db<br/>historical and operational records)]
    Node[Express TypeScript API<br/>auth and Prisma workflows]
    PostgreSQL[(PostgreSQL)]
    ML[FastAPI ML service]
    Artifacts[(model_artifacts.pkl)]

    Browser --> Streamlit
    Streamlit -->|login, register, logout<br/>HTTP-only cookie| Node
    Streamlit -->|meals, feedback, waste,<br/>surplus, requests, dashboard| SQLite
    Node --> PostgreSQL
    Node -->|demand planning| ML
    ML --> Artifacts
~~~

The two operational data stores are not synchronized. The Streamlit MVP continues to use its existing SQLite database so its historical records and completed dashboard remain available. The Node API uses the separate Prisma/PostgreSQL schema. Account authentication is shared with Streamlit through that API; records submitted in the SQLite pages do not automatically appear in PostgreSQL API queries, and vice versa.

## Technology

- Python, Streamlit, pandas, Plotly, SQLite
- FastAPI, Pydantic, scikit-learn, joblib
- Node.js, TypeScript, Express, Prisma, PostgreSQL
- bcryptjs password hashing, JWT in an HTTP-only cookie, Zod validation

## Install

Use Python 3.10+ and Node.js 20+.

~~~powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt -r ml-service\requirements.txt
cd server
npm.cmd ci
npm.cmd run prisma:generate
~~~

The existing foodloop.db file is used automatically by Streamlit. If it is missing, SQLite creates an empty database with the application tables. Startup only adds missing columns and tables; it does not seed demo records.

## Environment

Create server/.env using the blank template in server/.env.example. Set:

- DATABASE_URL to your PostgreSQL connection string.
- JWT_SECRET to a private random value of at least 32 characters.
- Optional PORT, CLIENT_URL, JWT_EXPIRES_IN, ML_SERVICE_URL, and ML_SERVICE_API_KEY.

For PowerShell, a random development JWT secret can be generated with:

~~~powershell
node -e "console.log(require('crypto').randomBytes(48).toString('base64url'))"
~~~

Set FOODLOOP_API_URL to the Node API origin. For local development only, this can be explicitly set to http://localhost:5000. In Streamlit Community Cloud, set FOODLOOP_API_URL in app secrets to the deployed HTTPS API origin. Set FOODLOOP_ML_URL when Streamlit calls the FastAPI service directly; set ML_SERVICE_API_KEY there when the ML service requires its shared service key. These are service settings; keep ML_SERVICE_API_KEY private.

For a fresh, empty PostgreSQL database only, create the Prisma tables with:

~~~powershell
cd server
npm.cmd run prisma:push
~~~

Review an existing PostgreSQL database before applying Prisma schema changes. Do not use the example database URL or a production secret in source control. Render uses the checked-in Prisma migration through prisma:deploy; it does not import or modify the Streamlit SQLite database. See [DEPLOYMENT.md](DEPLOYMENT.md) for Render and Streamlit Community Cloud steps.

## Start services

Run each service in its own PowerShell terminal from the project root.

~~~powershell
# Streamlit interface (uses the existing SQLite database)
.\.venv\Scripts\Activate.ps1
python -m streamlit run app.py
~~~

~~~powershell
# FastAPI ML service
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --app-dir ml-service --host 127.0.0.1 --port 8000
~~~

~~~powershell
# Node API (requires server/.env and PostgreSQL tables)
cd server
npm.cmd run dev
~~~

The Streamlit UI needs the Node API for account creation and login. The dashboard, feedback, meal history, waste, and redistribution pages continue to use SQLite directly.

## Train a local ML model

Start the FastAPI service using the command above. It exposes `POST /api/ml/train` on `http://127.0.0.1:8000`. The JSON body is an object with a `records` array. Each record requires `mealType`, positive `expectedStudents`, positive `actualStudents`, and positive `preparedKg`. Optional fields are `mealDate`, `menu`, `plateWasteKg`, `surplusKg`, `consumedKg`, and `notes`.

This PowerShell example uses five **synthetic** records to show the request shape. Replace them with reviewed historical meal records for meaningful training:

~~~powershell
$records = @(
    @{ mealDate = "2026-01-05"; mealType = "Lunch"; expectedStudents = 100; actualStudents = 92; preparedKg = 41.4; plateWasteKg = 2.3; surplusKg = 2.0 },
    @{ mealDate = "2026-01-06"; mealType = "Lunch"; expectedStudents = 110; actualStudents = 98; preparedKg = 44.1; plateWasteKg = 2.6; surplusKg = 2.4 },
    @{ mealDate = "2026-01-07"; mealType = "Lunch"; expectedStudents = 95; actualStudents = 90; preparedKg = 38.0; plateWasteKg = 1.8; surplusKg = 1.7 },
    @{ mealDate = "2026-01-08"; mealType = "Lunch"; expectedStudents = 105; actualStudents = 99; preparedKg = 42.0; plateWasteKg = 2.1; surplusKg = 1.9 },
    @{ mealDate = "2026-01-09"; mealType = "Lunch"; expectedStudents = 115; actualStudents = 104; preparedKg = 46.0; plateWasteKg = 2.8; surplusKg = 2.5 }
)
$body = @{ records = $records } | ConvertTo-Json -Depth 4
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/ml/train" `
    -Method Post -ContentType "application/json" -Body $body
~~~

At least five valid records are required. A successful response includes `success`, `message`, `trained`, `model_type`, `sample_count`, `trained_at`, `metrics`, and `evaluation_summary`. With fewer than five valid records, the service returns `trained: false` with an insufficient-data message and does not save a model. Five records meet the training minimum but are not enough for reliable evaluation; the service recommends at least 30 records.

A successful training run saves the model to `ml-service/app/model_artifacts.pkl`. Prediction checks this file with `joblib` and activates it only when the artifact is a valid trained model. That generated artifact is ignored by Git. If it is absent, invalid, or insufficient, `/api/ml/predict-demand` returns a labelled `STATISTICAL_BASELINE`: it uses matching history included in that prediction request when available, otherwise a valid saved per-meal baseline, and finally built-in portion and waste-rate defaults. `GET /api/ml/model-info` reports whether a trained model is active.

## Tests and checks

From the project root:

~~~powershell
.\.venv\Scripts\python.exe -m py_compile app.py auth_client.py workflows.py ml-service\app\main.py ml-service\app\training.py ml-service\app\prediction.py ml-service\app\preprocessing.py ml-service\app\evaluation.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pytest ml-service\tests -q
~~~

From server:

~~~powershell
npm.cmd run build
npm.cmd test
~~~

The ML tests isolate their model artifact in a temporary directory. They do not overwrite the saved production artifact.

### PostgreSQL integration testing

The current `server/tests/api.test.ts` tests API behavior with Supertest and placeholder environment settings. It covers health, authentication/role handling, request validation, and routing behavior; it does not connect to PostgreSQL, exercise Prisma-backed reads or writes, or test the `/ready` database check. Passing `npm.cmd test` therefore does not establish that the backend integrates successfully with a live PostgreSQL database.

Before relying on the PostgreSQL backend, test against a disposable PostgreSQL database: generate the Prisma client, apply the schema, start the API with a valid local `DATABASE_URL` and `JWT_SECRET`, confirm `/ready` reports the database connected, then exercise account registration/login and the database-backed feedback, meal history, waste, surplus/request, notification, and analytics workflows. The Node-to-FastAPI planning and training calls also need a separate service integration check. These live-service checks are not covered by the current API test file.

## Demo workflow

1. Start PostgreSQL, the Node API, and Streamlit. Start FastAPI to demonstrate demand predictions.
2. From Streamlit, register one Food Provider account and one Student account; register a Recipient Organization account as well.
3. As the provider, record a meal in Meal History with attendance, prepared quantity, plate waste, and unserved surplus. Check the Dashboard for the measured values.
4. Publish a surplus listing with the food safety confirmation.
5. As the recipient, submit a request and check My Requests.
6. As the provider, accept or reject the pending request. Acceptance reserves the quantity; it does not record collection or delivery.
7. As a student, submit feedback, review My Feedback History, and open Food Waste Information.
8. Open Food Waste Prediction with FastAPI running, then stop FastAPI and repeat to demonstrate the offline fallback message.

## Current limitations

- Streamlit operational records and Node/Prisma records live in separate databases and do not synchronize. Use the Streamlit pages for the presentation workflows and the Node API for its authenticated PostgreSQL endpoints.
- The existing SQLite schema has no student-to-meal attendance relationship. Student history therefore shows that student's feedback, not a personalized list of meals attended.
- Existing SQLite listings/requests without an owner email remain historical and are not assigned to newly registered providers. New listings are owner-scoped. Existing old request records may use the legacy donation_requests schema and are retained.
- The Streamlit session is held in server-side session state and expires after 12 hours of inactivity. In a multi-instance deployment, use a shared session store and HTTPS.
- No collection or delivery is asserted by the SQLite workflow. The provider can accept or reject a request; physical pickup is not tracked there.
- Cost analysis is an estimate, not a measured financial saving. Predictions are planning aids and are never mixed with historical measurements.
- No production accounts or credentials are bundled.

## Data safety

The Streamlit application uses the local `foodloop.db`; startup preserves existing rows and adds missing schema elements without seeding demo measurements. Keep local databases and backup copies out of source control.

The SQLite-to-PostgreSQL utility reads the local SQLite database in read-only mode and writes data-bearing SQL to `scripts/sqlite_migrated_data.sql`. That output can include operational records and free-text fields from the local database, so review and sanitize it before sharing or applying it. Generate it by providing existing PostgreSQL User UUIDs for a food provider, student, and recipient organization:

~~~powershell
python scripts/migrate_sqlite_to_postgres.py `
  --provider-user-id <provider-user-uuid> `
  --student-user-id <student-user-uuid> `
  --recipient-user-id <recipient-user-uuid>
~~~

The generated SQL checks that each account exists with the matching role and profile before migrating records. The utility does not create default users, profiles, or password hashes. Never commit the generated migration output or local database files.
