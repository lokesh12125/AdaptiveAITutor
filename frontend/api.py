"""
frontend/api.py
---------------
Backend connection settings and small API helpers shared by all pages.

The backend address comes from BACKEND_URL (env var or .env), so the
frontend works in Docker or on another host without code changes.

`api` is a drop-in for `requests` that adds the signed-in user's bearer token
to every call. The token lives in the Streamlit session on the server side and
is never sent to the browser.
"""

from __future__ import annotations

import os

import requests
import streamlit as st


def _backend_url() -> str:
    url = os.getenv("BACKEND_URL")
    if not url:
        try:
            from config import get_settings

            url = get_settings().backend_url
        except Exception:
            url = "http://localhost:8000"
    return url.rstrip("/")


BACKEND = _backend_url()

_SESSION_KEYS = ("auth_token", "authenticated", "user", "user_id", "username", "display_name", "role")


class _AuthedClient:
    """`requests`-like client that sends the session's bearer token."""

    def request(self, method: str, url: str, **kwargs) -> requests.Response:
        headers = dict(kwargs.pop("headers", None) or {})
        token = st.session_state.get("auth_token")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        response = requests.request(method, url, headers=headers, **kwargs)
        if response.status_code == 401 and token:
            # Expired, revoked or password changed: send the user back to sign-in.
            clear_session()
            st.session_state["auth_notice"] = error_detail(response)
        return response

    def get(self, url: str, **kwargs) -> requests.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> requests.Response:
        return self.request("POST", url, **kwargs)

    def patch(self, url: str, **kwargs) -> requests.Response:
        return self.request("PATCH", url, **kwargs)

    def delete(self, url: str, **kwargs) -> requests.Response:
        return self.request("DELETE", url, **kwargs)


api = _AuthedClient()


def auth_enabled() -> bool:
    """Whether the backend requires sign-in (cached per session)."""
    if "backend_auth_enabled" not in st.session_state:
        try:
            st.session_state["backend_auth_enabled"] = bool(
                requests.get(f"{BACKEND}/health", timeout=5).json().get("auth_enabled", True)
            )
        except (requests.RequestException, ValueError):
            return True  # assume sign-in is needed; don't cache a failed probe
    return st.session_state["backend_auth_enabled"]


def login(username: str, password: str) -> str:
    """Sign in. Returns an error message, or "" on success."""
    try:
        resp = requests.post(f"{BACKEND}/api/auth/login",
                             json={"username": username, "password": password}, timeout=15)
    except requests.RequestException as exc:
        return f"Cannot reach the backend: {exc}"
    if resp.status_code != 200:
        return error_detail(resp)
    body = resp.json()
    store_session(body["access_token"], body["user"])
    return ""


def store_session(token: str, user: dict) -> None:
    st.session_state.update(
        auth_token=token, authenticated=True, user=user, user_id=user.get("id"),
        username=user.get("username"), display_name=user.get("display_name"), role=user.get("role"),
    )
    st.session_state.pop("auth_notice", None)


def clear_session() -> None:
    for key in _SESSION_KEYS:
        st.session_state.pop(key, None)


def current_role() -> str:
    """Role of the signed-in user ("admin" when the backend has auth disabled)."""
    if not auth_enabled():
        return "admin"
    return (st.session_state.get("user") or {}).get("role", "")


def error_detail(response: requests.Response) -> str:
    """Human-readable error message from an API error response."""
    try:
        body = response.json()
        return str(body.get("detail") or body.get("error") or response.text)
    except ValueError:
        return response.text


def fetch_collections() -> dict:
    """{"default": name, "collections": [{"name", "documents", "total_chunks"}, ...]}"""
    try:
        resp = api.get(f"{BACKEND}/rag/collections", timeout=10)
        if resp.status_code == 200:
            return resp.json()
    except requests.RequestException:
        pass
    return {"default": "default", "collections": [{"name": "default", "documents": 0, "total_chunks": 0}]}


def collection_selector(label: str, key: str, help_text: str = "") -> str:
    """Selectbox of existing reference-document collections. Returns the chosen name."""
    data = fetch_collections()
    collections = data.get("collections", [])
    names = [c["name"] for c in collections] or [data.get("default", "default")]
    counts = {c["name"]: c.get("documents", 0) for c in collections}
    default = data.get("default", "default")
    index = names.index(default) if default in names else 0
    return st.selectbox(
        label,
        names,
        index=index,
        key=key,
        format_func=lambda n: f"{n} ({counts.get(n, 0)} docs)",
        help=help_text or "Teacher reference documents from this collection are used as grading context.",
    )
