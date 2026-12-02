"""
frontend/init.py
----------------
Application bootstrap: injects CSS, configures page, renders sidebar.
"""

from html import escape

import streamlit as st
from frontend.components.style import inject_css


def bootstrap() -> None:
    """One-time page config, CSS injection, and sidebar rendering."""

    st.set_page_config(
        page_title="ExplainGrade-AI",
        page_icon="🎓",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    inject_css()

    # Initialize session state
    if "authenticated" not in st.session_state:
        st.session_state["authenticated"] = False
    if "user" not in st.session_state:
        st.session_state["user"] = None

    _render_sidebar()


def _render_sidebar() -> None:
    """Render the navigation sidebar with logo, links, and system info."""

    with st.sidebar:
        # Sidebar header
        st.markdown(
            """
            <div id="sidebar-header-wrapper">
                <div style="
                    display: flex;
                    align-items: center;
                    gap: 10px;
                    padding: 8px 0 16px;
                    border-bottom: 1px solid #E5E7EB;
                    margin-bottom: 16px;
                ">
                    <div style="
                        background: linear-gradient(135deg, #8B5CF6, #EC4899);
                        border-radius: 12px;
                        width: 40px;
                        height: 40px;
                        display: flex;
                        align-items: center;
                        justify-content: center;
                        color: white;
                        font-size: 1.2rem;
                        font-weight: 900;
                    ">EG</div>
                    <div>
                        <div style="font-weight: 800; color: #1E1B4B; font-size: 1rem; line-height: 1.2;">
                            ExplainGrade-AI
                        </div>
                        <div style="font-size: 0.72rem; color: #6B7280; font-weight: 600;">
                            Enterprise v2.0
                        </div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # User info
        if st.session_state.get("authenticated"):
            user = st.session_state.get("user", {})
            role_icon = {"admin": "🛡️", "teacher": "👩‍🏫", "student": "🎓"}.get(user.get("role", ""), "👤")
            st.markdown(
                f"""
                <div style="padding:8px 10px; background:#F0FDF4; border-radius:8px; border:1px solid #BBF7D0; margin-bottom:12px;">
                    <span style="font-weight:700; font-size:0.85rem;">{role_icon} {escape(str(user.get('display_name', 'User')))}</span>
                    <br><span style="font-size:0.72rem; color:#6B7280;">@{escape(str(user.get('username', '')))} · {escape(str(user.get('role', '')).title())}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

        # System info
        st.markdown(
            """
            <div style="margin-top: 16px; padding-top: 16px; border-top: 1px solid #E5E7EB;">
                <div style="font-size: 0.72rem; color: #9CA3AF; text-align: center;">
                    Powered by Gemini · FAISS · RAG<br>
                    <span style="font-weight:700; color:#8B5CF6;">Enterprise AI Platform</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
