"""Deployment self-check for administrators."""

from fastapi.testclient import TestClient

import app.main as main
from app.auth import hash_password
from config import reset_settings
from database.repository import Repository

STRONG = "a-strong-test-passphrase"


def _client(monkeypatch, **env):
    monkeypatch.setenv("AUTH_ENABLED", "true")
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    reset_settings()
    return TestClient(main.app, raise_server_exceptions=False)


def _login(client, username, password):
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_security_check_reports_demo_passwords_and_missing_llm(monkeypatch):
    Repository.create_user("admin", hash_password("admin123"), "Admin", "admin")
    Repository.create_user("ms.rao", hash_password(STRONG), "Ms Rao", "teacher")
    with _client(monkeypatch, GEMINI_API_KEY="", OPENAI_API_KEY="", ANTHROPIC_API_KEY="") as client:
        report = client.get("/api/admin/security-check", headers=_login(client, "admin", "admin123")).json()
        assert report["ok"] is False
        messages = " ".join(i["message"] for i in report["issues"])
        assert "admin" in messages and "published passwords" in messages
        assert "No LLM API key" in messages
        assert report["issues"][0]["level"] == "critical"
        assert all(i["fix"] for i in report["issues"])

        teacher = _login(client, "ms.rao", STRONG)
        assert client.get("/api/admin/security-check", headers=teacher).status_code == 403
        assert client.get("/api/admin/security-check").status_code == 401


def test_security_check_is_clean_for_a_good_configuration(monkeypatch):
    Repository.create_user("root", hash_password(STRONG), "Root", "admin")
    with _client(monkeypatch, GEMINI_API_KEY="AIza-test-key", ALLOW_RULE_BASED_FALLBACK="false") as client:
        report = client.get("/api/admin/security-check", headers=_login(client, "root", STRONG)).json()
        assert report["ok"] is True
        assert not [i for i in report["issues"] if i["level"] == "critical"]
