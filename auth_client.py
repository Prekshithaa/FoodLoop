"""Cookie-backed client for the existing FoodLoop Node authentication API."""
import os
import requests

ROLE_LABELS = {
    "STUDENT": "Student",
    "FOOD_PROVIDER": "Food Provider",
    "RECIPIENT_ORGANIZATION": "Recipient Organization",
}
AUTH_API_URL = os.getenv("FOODLOOP_API_URL", "http://localhost:5000").rstrip("/")


def new_auth_session():
    return requests.Session()


def _post(session, path, payload=None):
    try:
        response = session.post(f"{AUTH_API_URL}/api/auth/{path}", json=payload or {}, timeout=5)
    except requests.RequestException as exc:
        return None, f"Authentication service is unavailable ({exc.__class__.__name__}). Start the Node API and try again."
    try:
        result = response.json()
    except ValueError:
        return None, "Authentication service returned an invalid response."
    if not response.ok or not result.get("success"):
        message = result.get("message", "Authentication could not be completed.")
        errors = result.get("errors") or []
        if errors:
            detail = "; ".join(f"{item.get('field', 'input')}: {item.get('message', 'invalid')}" for item in errors)
            message = f"{message}: {detail}"
        return None, message
    return result.get("data"), None


def authenticate(session, email, password):
    return _post(session, "login", {"email": email.strip(), "password": password})


def register(session, name, email, password, role, details):
    if role == "STUDENT":
        path = "register/student"
        payload = {"fullName": name, "email": email, "password": password, **details}
    elif role == "FOOD_PROVIDER":
        path = "register/provider"
        payload = {"organizationName": name, "email": email, "password": password, **details}
    elif role == "RECIPIENT_ORGANIZATION":
        path = "register/recipient"
        payload = {"organizationName": name, "email": email, "password": password, **details}
    else:
        return None, "Select a supported account role."
    return _post(session, path, payload)


def logout(session):
    try:
        session.post(f"{AUTH_API_URL}/api/auth/logout", timeout=5)
    except requests.RequestException:
        pass
    finally:
        session.cookies.clear()
