"""
frontend/pages/6_Login.py
-------------------------
Sign-in and account page. Signing in goes through the API (POST
/api/auth/login); the returned token is kept in the Streamlit session and
sent with every API call (see frontend/api.py).

Signed-in users can change their password; students see their own recent
results; admins manage accounts.
"""
import sys as _sys
from pathlib import Path as _Path
_root = str(_Path(__file__).resolve().parent.parent.parent)
if _root not in _sys.path:
    _sys.path.insert(0, _root)

import pandas as pd
import streamlit as st

from frontend.api import BACKEND, api, auth_enabled, clear_session, error_detail, login, store_session
from frontend.components.ui import styled_card


def render() -> None:
    if not auth_enabled():
        st.info("Sign-in is turned off on the server (AUTH_ENABLED=false), so everyone has full access. "
                "Turn it on before sharing this app with anyone.")
        return
    if not st.session_state.get("auth_token"):
        render_login()
        return
    _render_account()


def render_login() -> None:
    st.markdown(
        """
        <div class="hero" style="padding: 24px 32px; text-align:center;">
            <div class="hero-kicker">ExplainGrade-AI</div>
            <h1 style="font-size: 1.8rem;">🔐 Sign in</h1>
            <p>Teachers grade and review; students practise and see their own results.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    notice = st.session_state.pop("auth_notice", None)
    if notice:
        st.warning(notice)
    _, center, _ = st.columns([1, 2, 1])
    with center:
        with st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Sign in", use_container_width=True, type="primary")
        if submitted:
            if not username or not password:
                st.error("Enter your username and password.")
            else:
                error = login(username.strip(), password)
                if error:
                    st.error(error)
                else:
                    st.rerun()
        st.caption("First start: the admin password is in data/initial_admin_password.txt "
                   "(or ADMIN_PASSWORD in .env). Accounts can also be managed with "
                   "`python -m scripts.manage`.")


def _render_account() -> None:
    user = st.session_state.get("user") or {}
    st.markdown(
        f"""
        <div class="hero" style="padding: 24px 32px;">
            <div class="hero-kicker">Account</div>
            <h1 style="font-size: 1.8rem;">👤 {_esc(user.get('display_name', ''))}</h1>
            <p>@{_esc(user.get('username', ''))} · {_esc(user.get('role', '').title())}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("Sign out"):
        clear_session()
        st.rerun()

    with styled_card("🔑 Change password", "Signs out your other sessions"):
        with st.form("password_form", clear_on_submit=True):
            current = st.text_input("Current password", type="password")
            new = st.text_input("New password (10+ characters)", type="password")
            repeat = st.text_input("Repeat new password", type="password")
            if st.form_submit_button("Change password"):
                if new != repeat:
                    st.error("The new passwords do not match.")
                else:
                    resp = api.post(f"{BACKEND}/api/auth/change-password",
                                    json={"current_password": current, "new_password": new}, timeout=15)
                    if resp.status_code == 200:
                        store_session(resp.json()["access_token"], user)
                        st.success("Password changed.")
                    else:
                        st.error(error_detail(resp))

    if user.get("role") == "student":
        _render_my_results()
    if user.get("role") == "admin":
        _render_user_admin(user)


def _render_my_results() -> None:
    with styled_card("📜 My recent results", "Your practice evaluations"):
        resp = api.get(f"{BACKEND}/api/evaluations/history", params={"limit": 20}, timeout=15)
        rows = resp.json().get("evaluations", []) if resp.status_code == 200 else []
        if not rows:
            st.caption("No evaluations yet. Try one on the Evaluate Text page.")
            return
        st.dataframe(pd.DataFrame([{
            "Question": r["question"], "Score": r["final_score"], "Grade": r["grade"],
            "Teacher checked": "✓" if r.get("teacher_score") is not None else "",
            "When": (r.get("created_at") or "")[:16].replace("T", " "),
        } for r in rows]), hide_index=True, use_container_width=True)


def _render_user_admin(me: dict) -> None:
    with styled_card("👥 Users", "Create accounts, change roles, disable access"):
        resp = api.get(f"{BACKEND}/api/auth/users", timeout=15)
        users = resp.json().get("users", []) if resp.status_code == 200 else []
        if users:
            st.dataframe(pd.DataFrame([{
                "Username": u["username"], "Name": u["display_name"], "Role": u["role"],
                "Active": "✓" if u["is_active"] else "✗",
                "Last sign-in": (u.get("last_login_at") or "")[:16].replace("T", " "),
            } for u in users]), hide_index=True, use_container_width=True)

        with st.expander("➕ Create a user"):
            with st.form("create_user", clear_on_submit=True):
                c1, c2 = st.columns(2)
                username = c1.text_input("Username")
                name = c2.text_input("Display name")
                role = c1.selectbox("Role", ["teacher", "student", "admin"])
                password = c2.text_input("Initial password (10+ characters)", type="password")
                if st.form_submit_button("Create user"):
                    created = api.post(f"{BACKEND}/api/auth/users", json={
                        "username": username, "display_name": name or username, "role": role, "password": password,
                    }, timeout=15)
                    if created.status_code == 200:
                        st.success(f"Created {role} '{username}'.")
                        st.rerun()
                    else:
                        st.error(error_detail(created))

        others = [u for u in users if u["id"] != me.get("id")]
        if others:
            with st.expander("✏️ Change a user"):
                labels = {u["id"]: f"{u['username']} ({u['role']}{'' if u['is_active'] else ', disabled'})" for u in others}
                user_id = st.selectbox("User", list(labels), format_func=labels.get)
                target = next(u for u in others if u["id"] == user_id)
                c1, c2 = st.columns(2)
                role = c1.selectbox("Role", ["student", "teacher", "admin"],
                                    index=["student", "teacher", "admin"].index(target["role"]), key=f"role_{user_id}")
                active = c2.checkbox("Active", value=target["is_active"], key=f"active_{user_id}")
                password = st.text_input("Reset password (optional)", type="password", key=f"pw_{user_id}")
                if st.button("Save changes"):
                    payload = {"role": role, "is_active": active}
                    if password:
                        payload["password"] = password
                    saved = api.patch(f"{BACKEND}/api/auth/users/{user_id}", json=payload, timeout=15)
                    if saved.status_code == 200:
                        st.success("Saved.")
                        st.rerun()
                    else:
                        st.error(error_detail(saved))


def _esc(value) -> str:
    from html import escape

    return escape(str(value or ""))
