"""
frontend/app.py
---------------
Streamlit application entry point: sign-in gate and role-aware navigation.
"""

import sys
from pathlib import Path

# Ensure project root is on sys.path for all imports
_project_root = str(Path(__file__).resolve().parent.parent)
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from frontend.init import bootstrap
import streamlit as st

# ── Bootstrap (page config, CSS, sidebar) ────
bootstrap()

from frontend.api import auth_enabled, current_role  # noqa: E402

# (label, module attribute in frontend.pages or "home", minimum role)
PAGES = [
    ("🏠 Dashboard", "home", "teacher"),
    ("✍️ Evaluate Text", "_1_Evaluate_Text", "student"),
    ("📄 Evaluate File", "_2_Evaluate_File", "teacher"),
    ("📝 Exams", "_9_Exams", "teacher"),
    ("🏫 Class Insights", "_10_Class_Insights", "teacher"),
    ("📦 Batch Experiment", "_3_Batch_Experiment", "teacher"),
    ("📚 Teacher Documents", "_4_Teacher_Documents", "teacher"),
    ("🧑‍🏫 Review Queue", "_8_Review_Queue", "teacher"),
    ("📈 Analytics", "_5_Analytics", "teacher"),
    ("🔍 Search", "_7_Search", "teacher"),
    ("👤 Account", "_6_Login", "student"),
]
_LEVEL = {"student": 1, "teacher": 2, "admin": 3}

# ── Sign-in gate ─────────────────────────────
if auth_enabled() and not st.session_state.get("auth_token"):
    from frontend.pages import _6_Login as login_page

    login_page.render_login()
    st.stop()

level = _LEVEL.get(current_role(), 0)
allowed = [(label, target) for label, target, role in PAGES if level >= _LEVEL[role]]

page = st.sidebar.radio("Navigation", [label for label, _ in allowed], label_visibility="collapsed")
target = dict(allowed)[page]

# ── Route to Page ────────────────────────────
if target == "home":
    from frontend.home import render
    render()
else:
    import frontend.pages as pages

    getattr(pages, target).render()

# A call during this run may have found the session expired.
if auth_enabled() and not st.session_state.get("auth_token"):
    st.rerun()
