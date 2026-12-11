# FoodLoop deployment

## Architecture and data

FoodLoop's frontend is the Streamlit Community Cloud app at
https://foodloop-yqpq6i2eyttjkmwxevn8rb.streamlit.app/. The Python app remains the
frontend. It calls the Express API from the Streamlit server using requests; the
user's browser does not call Express directly.

The Streamlit application uses the existing foodloop.db SQLite file. Express uses
PostgreSQL through Prisma. These databases are separate and are not synchronized.
The Render Blueprint creates an empty PostgreSQL database and applies the Node API's
Prisma migrations. It does not copy, modify, or delete SQLite records. Do not run the
SQLite migration script or change database URLs as part of auth deployment.

## Deploy the Node API and ML service on Render

1. Push this repository to a GitHub repository accessible to Render.
2. In Render, create a Blueprint using this repository's render.yaml.
3. The Blueprint currently selects free plans. It creates foodloop-api,
   foodloop-ml, and a separate free PostgreSQL database. The free database is
   temporary and expires under Render's free database policy; it is for evaluation,
   not durable production data. Do not select or deploy paid resources without
   approval. A durable production database and persistent ML model disk require a
   separately approved hosting plan.
4. Wait for the API and ML services to finish their first start. Check
   https://<foodloop-api-render-host>/health and /ready. /health checks the process;
   /ready must return HTTP 200 and database: connected.
5. Copy the API's assigned HTTPS origin, with no path, into Streamlit secrets as
   FOODLOOP_API_URL. For example, use https://foodloop-api.onrender.com only if
   that is the actual assigned Render URL.
6. Copy the ML service's assigned HTTPS origin into FOODLOOP_ML_URL. The Blueprint
   shares ML_SERVICE_API_KEY between the Node API and ML service. To let Streamlit
   call the protected ML service directly, also copy that generated value into
   Streamlit secrets. The Streamlit app continues to show its local historical
   calculations if ML is unavailable.

## Configure Streamlit Community Cloud

Open the deployed app's Manage app page, then Settings → Secrets. Add TOML with the
deployed Render origins (no trailing slash, path, or quotes around the values beyond
TOML syntax):

    FOODLOOP_API_URL = "https://<actual-foodloop-api-host>"
    FOODLOOP_ML_URL = "https://<actual-foodloop-ml-host>"
    ML_SERVICE_API_KEY = "<generated-render-service-key>"

FOODLOOP_API_URL is required for login, account creation, logout, and API session
restoration. The Python client also reads it from the process environment for local
development. There is no localhost production fallback. Restart/reboot the Streamlit
app after saving secrets.

The Streamlit server retains the Express HTTP-only auth cookie in a per-browser
requests.Session, shared by reruns in that Streamlit session. Login and successful
registration set the cookie; /api/auth/me restores the user from that cookie when
the UI initializes; logout calls /api/auth/logout and clears the client cookie.
This does not make authentication persist across a completely new Streamlit browser
session. Users may need to log in again after closing/reloading into a new session.

## API configuration

Render sets DATABASE_URL to the Blueprint's PostgreSQL database, generates
JWT_SECRET and ML_SERVICE_API_KEY, and wires ML_SERVICE_URL to the ML service.
CLIENT_URL is set to the exact Streamlit app origin for any browser-origin requests.
Streamlit's server-to-server auth requests do not depend on CORS or browser cookie
policies.

For a local API, set DATABASE_URL, a random JWT_SECRET of at least 32 characters,
and CLIENT_URL before starting the server. Set FOODLOOP_API_URL in the Python
environment to the API origin. Localhost is valid only when explicitly configured
for local development.

## Verify deployment

After configuring secrets, open the Streamlit URL and check login against a known
test account. Test logout and sign-in again. Registration should be tested only
against the deployed API with a unique test email; successful mocked/local tests do
not prove deployed registration. Check the Render API logs and /ready if requests
fail. Free Render services may sleep between requests, so their first request can
take longer while they start.

The integration tests in tests/test_security.py exercise URL configuration,
login, all registration route mappings, error responses, session restoration, and
logout with mocked HTTP responses. The Express API tests cover API routing,
validation, and CORS behavior. Neither suite contacts the deployed Render API.
