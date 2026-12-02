"""
frontend/pages/7_Search.py
--------------------------
Global search across evaluations.
"""
import sys as _sys
from pathlib import Path as _Path
_root = str(_Path(__file__).resolve().parent.parent.parent)
if _root not in _sys.path:
    _sys.path.insert(0, _root)


import requests
import streamlit as st
import pandas as pd

from frontend.components.ui import styled_card, render_evaluation_result

from frontend.api import BACKEND
from frontend.api import api


def render() -> None:
    st.markdown(
        """
        <div class="hero" style="padding: 24px 32px;">
            <div class="hero-kicker">Search</div>
            <h1 style="font-size: 1.8rem;">🔍 Search Evaluations</h1>
            <p>Search through past evaluations by question, answer content, or topic.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with styled_card("🔎 Search", "Find evaluations by keyword"):
        query = st.text_input(
            "Search query",
            placeholder="e.g., photosynthesis, Newton's Law, DNA...",
            key="search_query",
        )
        limit = st.slider("Max results", 5, 50, 20)
        search_clicked = st.button("🔍 Search", use_container_width=True)

    if search_clicked and query and query.strip():
        try:
            resp = api.get(
                f"{BACKEND}/api/search",
                params={"q": query.strip(), "limit": limit},
                timeout=15,
            )

            if resp.status_code == 200:
                data = resp.json()
                results = data.get("results", [])

                if results:
                    st.markdown(f'<span class="status-pill">{len(results)} result(s) found</span>', unsafe_allow_html=True)

                    df = pd.DataFrame(results)
                    display_cols = [c for c in ["question", "final_score", "grade", "evaluation_method", "status", "created_at"] if c in df.columns]
                    if display_cols:
                        st.dataframe(df[display_cols], use_container_width=True, hide_index=True)

                    # Detailed view
                    for r in results:
                        with st.expander(f"📝 {r.get('question', 'Unknown')[:80]} — Score: {r.get('final_score', 'N/A')}"):
                            eval_id = r.get("id")
                            if eval_id:
                                try:
                                    detail_resp = api.get(f"{BACKEND}/api/evaluations/{eval_id}", timeout=10)
                                    if detail_resp.status_code == 200:
                                        full_eval = detail_resp.json()
                                        render_evaluation_result(full_eval, compact=True)
                                    else:
                                        st.json(r)
                                except Exception:
                                    st.json(r)
                            else:
                                st.json(r)
                else:
                    st.info(f"No evaluations found matching '{query}'.")
            else:
                st.error(f"Search error: {resp.text}")
        except requests.ConnectionError:
            st.error("Cannot connect to backend.")
        except Exception as e:
            st.error(f"Error: {e}")
    elif search_clicked:
        st.warning("Please enter a search query.")
