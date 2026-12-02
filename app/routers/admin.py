"""
app/routers/admin.py
--------------------
Deployment self-check for administrators: configuration problems that make
a live deployment insecure or unable to grade, each with how to fix it.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends

from app.auth import require_admin

router = APIRouter(tags=["Admin"])


def security_report() -> dict:
    from app.auth import demo_password_accounts
    from config import get_settings

    settings = get_settings()
    issues: list = []

    def add(level: str, message: str, fix: str) -> None:
        issues.append({"level": level, "message": message, "fix": fix})

    if not settings.auth_enabled:
        add("critical", "Sign-in is disabled: everyone who can reach the server is an administrator.",
            "Set AUTH_ENABLED=true in .env and restart the API.")
    weak = demo_password_accounts() if settings.auth_enabled else []
    if weak:
        add("critical", f"Demo accounts still use their published passwords: {', '.join(weak)}.",
            "Change their passwords (Account page, or `python -m scripts.manage set-password NAME`) or deactivate them.")
    if (Path(settings.data_dir) / "initial_admin_password.txt").exists():
        add("warning", "The generated first-admin password file still exists on the server.",
            "After changing the admin password, delete data/initial_admin_password.txt.")
    if not [p for p in settings.provider_order if settings.api_key_for(p)]:
        add("critical", "No LLM API key is configured, so answers cannot be graded.",
            "Set GEMINI_API_KEY (or OPENAI_API_KEY / ANTHROPIC_API_KEY) in .env and restart the API.")
    if settings.allow_rule_based_fallback:
        add("warning", "The offline keyword estimate is enabled; it is much less accurate than AI grading.",
            "Set ALLOW_RULE_BASED_FALLBACK=false unless you are running a demo without an API key.")
    if settings.secret_key and len(settings.secret_key) < 32:
        add("warning", "SECRET_KEY is shorter than 32 characters and is being ignored.",
            "Use 32+ random characters, or leave it empty to use the generated secret in data/.jwt_secret.")
    if settings.debug:
        add("warning", "DEBUG is on, which can expose internal details in errors.", "Set DEBUG=false.")
    if settings.seed_demo_users:
        add("warning", "SEED_DEMO_USERS is on: an empty database would get accounts with published passwords.",
            "Set SEED_DEMO_USERS=false.")
    if settings.database_url.startswith("sqlite"):
        add("info", "Using SQLite. Fine for one server and a class; use PostgreSQL for larger deployments.",
            "Set DATABASE_URL=postgresql+psycopg://… (Docker Compose does this for you).")
    if "*" in settings.cors_origin_list:
        add("info", "CORS allows any origin. Not needed when the web app is served from the same origin.",
            "Set CORS_ORIGINS to your site's address, e.g. https://grade.example.edu.")

    order = {"critical": 0, "warning": 1, "info": 2}
    issues.sort(key=lambda i: order[i["level"]])
    return {"ok": not any(i["level"] == "critical" for i in issues), "issues": issues}


@router.get("/api/admin/security-check", dependencies=[Depends(require_admin)])
def security_check():
    """Configuration problems for a live deployment, most serious first."""
    return security_report()
