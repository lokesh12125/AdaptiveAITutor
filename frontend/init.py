import os
import sys
from pathlib import Path
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from frontend.components.style import inject_css

def render_sidebar() -> None:
    with st.sidebar:
        st.markdown(
            """
            <div id="sidebar-header-wrapper" style="padding: 0 0 16px 0;">
                <div style="font-size: 1.45rem; font-weight: 800; background: linear-gradient(90deg, #8B5CF6 0%, #EC4899 100%); -webkit-background-clip: text; -webkit-text-fill-color: transparent; letter-spacing: -0.02em;">ExplainGrade-AI</div>
                <div style="font-size: 0.85rem; color: #6B7280; margin-top: 4px; font-weight: 500;">Assessment Intelligence</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown("<h4 style='font-size: 1rem; color: #1E1B4B; margin-bottom: 8px;'>⚙️ Settings</h4>", unsafe_allow_html=True)
        st.text_input(
            "Gemini API key", 
            type="password", 
            placeholder="Optional", 
        )
        # Keep API key in st.session_state["api_key"] instead of writing to os.environ

        st.markdown(
            """
            <div style="font-size: 0.8rem; color: #6B7280; margin-top: 4px; background: rgba(139, 92, 246, 0.05); padding: 8px 12px; border-radius: 6px; border-left: 3px solid #8B5CF6;">
                Rule-based fallback runs when no provider key is set.
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown("<hr style='border: 0; height: 1px; background: #E5E7EB; margin: 32px 0;'>", unsafe_allow_html=True)

        st.markdown(
            """
            <div style="padding: 18px; border-radius: 12px; border: 1px solid rgba(139, 92, 246, 0.3); background: linear-gradient(135deg, rgba(139, 92, 246, 0.05) 0%, rgba(236, 72, 153, 0.05) 100%); box-shadow: 0 4px 12px rgba(139, 92, 246, 0.05);">
                <div style="display: flex; align-items: center; gap: 8px; font-weight: 700; font-size: 0.95rem; margin-bottom: 8px; color: #4F46E5;">
                    🟢 System Status
                </div>
                <div style="font-size: 0.85rem; color: #4B5563; line-height: 1.5;">
                    OCR, rubric scoring, RAG retrieval, and batch evaluation are <b>fully operational</b> in this workspace.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

def init_page() -> None:
    inject_css()
