"""Cookie-backed client for the FoodLoop Express authentication API."""
import os
from urllib.parse import urlparse

import requests

ROLE_LABELS = {
    "STUDENT": "Student",
    "FOOD_PROVIDER": "Food Provider",
    "RECIPIENT_ORGANIZATION": "Recipient Organization",
}


def get_api_url():
    """Read the API origin from the process environment or Streamlit secrets."""
    configured = os.getenv("FOODLOOP_API_URL", "").strip()
    if not configured:
        try:
            import streamlit as st
            configured = str(st.secrets.get("FOODLOOP_API_URL", "")).strip()
        except Exception:
            # Streamlit is optional for unit tests and secrets may not be configured locally.
            configured = ""
    if not configured:
        return None

    configured = configured.rstrip("/")
    parsed = urlparse(configured)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("FOODLOOP_API_URL must be an http(s) API origin, without an /api path.")
    if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        raise ValueError("FOODLOOP_API_URL must be the API origin only, without a path or query.")
    return configured


def new_auth_session():
    return requests.Session()


def _post(session, path, payload=None):
    api_url = get_api_url()
    if not api_url:
        return None, "Authentication is not configured. Set FOODLOOP_API_URL in Streamlit secrets or the environment."
    try:
        response = session.post(f"{api_url}/api/auth/{path}", json=payload or {}, timeout=60)
    except requests.RequestException as exc:
        return None, f"Authentication service is unavailable ({exc.__class__.__name__}). Check the configured FoodLoop API URL and try again."
    try:
        result = response.json()
    except ValueError:
        return None, "Authentication service returned an invalid response."
    if not isinstance(result, dict):
        return None, "Authentication service returned an invalid response."
    if not response.ok or not result.get("success"):
        message = result.get("message", "Authentication could not be completed.")
        errors = result.get("errors") or []
        if errors:
            detail = "; ".join(
                f"{item.get('field', 'input')}: {item.get('message', 'invalid')}"
                for item in errors if isinstance(item, dict)
            )
            if detail:
                message = f"{message}: {detail}"
        return None, message
    data = result.get("data")
    if not isinstance(data, dict) or not data.get("id") or not data.get("role"):
        return None, "Authentication service returned an incomplete user profile."
    return data, None


def authenticate(session, email, password):
    return _post(session, "login", {"email": email.strip(), "password": password})


def register(session, name, email, password, role, details):
    if role == "STUDENT":
        path = "register/student"
        payload = {"fullName": name.strip(), "email": email.strip(), "password": password, **details}
    elif role == "FOOD_PROVIDER":
        path = "register/provider"
        payload = {"organizationName": name.strip(), "email": email.strip(), "password": password, **details}
    elif role == "RECIPIENT_ORGANIZATION":
        path = "register/recipient"
        payload = {"organizationName": name.strip(), "email": email.strip(), "password": password, **details}
    else:
        return None, "Select a supported account role."
    return _post(session, path, payload)


def restore_authentication(session):
    """Restore the authenticated user from this Streamlit session's API cookie jar."""
    api_url = get_api_url()
    if not api_url:
        return None, "Authentication is not configured. Set FOODLOOP_API_URL in Streamlit secrets or the environment."
    try:
        response = session.get(f"{api_url}/api/auth/me", timeout=60)
    except requests.RequestException as exc:
        return None, f"Authentication service is unavailable ({exc.__class__.__name__}). Check the configured FoodLoop API URL and try again."
    try:
        result = response.json()
    except ValueError:
        return None, "Authentication service returned an invalid response."
    if response.status_code == 401:
        return None, None
    if not response.ok or not isinstance(result, dict) or not result.get("success"):
        return None, (result.get("message", "Could not restore the FoodLoop session.") if isinstance(result, dict) else "Authentication service returned an invalid response.")
    user = result.get("data")
    if not isinstance(user, dict) or not user.get("id") or not user.get("role"):
        return None, "Authentication service returned an incomplete user profile."
    return user, None


def logout(session):
    api_url = get_api_url()
    try:
        if api_url:
            session.post(f"{api_url}/api/auth/logout", timeout=60)
    except requests.RequestException:
        pass
    finally:
        session.cookies.clear()
