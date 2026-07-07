import streamlit as st
from frontend.utils import (
    index_teacher_document,
    get_rag_status_api,
    reset_rag_index_api,
    retrieve_rag_context_api
)
from frontend.components.ui import card_open, card_close, muted_label, metric_card

import os

left_hero, right_hero = st.columns([2.5, 1], gap="large")

with left_hero:
    st.markdown("<h1 style='margin-bottom: 0;'>Teacher Documents</h1>", unsafe_allow_html=True)
    st.markdown(
        """
        <p style='color: var(--subtext); font-size: 1.05rem; margin-top: 10px; line-height: 1.6;'>
            Power the AI with your curriculum. Upload syllabus documents, textbook chapters, or reference guides to create a "Ground Truth" for grading.
            <br><br>
            <strong>Why is this required?</strong>
            <ul style='color: var(--subtext); font-size: 0.95rem; margin-top: 4px;'>
                <li>Prevents the AI from hallucinating or using generic internet knowledge.</li>
                <li>Ensures answers are graded strictly against your specific course material.</li>
                <li>Enables highly accurate, context-aware feedback for students.</li>
            </ul>
        </p>
        """, 
        unsafe_allow_html=True
    )

with right_hero:
    image_path = os.path.join(os.path.dirname(__file__), "..", "assets", "teacher_docs.png")
    if os.path.exists(image_path):
        st.image(image_path, use_container_width=True)

def render_retrieval_results(results: list[dict]) -> None:
    if not results:
        st.info("No retrieval results found.")
        return
    for result in results:
        st.markdown(
            f"""
            <div class="soft-callout" style="margin-bottom:12px;">
                <b style="color:#0F172A;">Rank {result.get("rank", "-")} · Score {result.get("score", 0.0):.3f}</b><br>
                <span style="color:#64748B;">{result.get("source", "reference")}</span><br><br>
                {result.get("text", "")}
            </div>
            """,
            unsafe_allow_html=True,
        )

def render_rag_status() -> None:
    try:
        status = get_rag_status_api()
    except Exception as exc:
        st.warning(str(exc))
        return

    cols = st.columns(3)
    docs = status.get("documents", [])
    metric_card(cols[0], "Indexed Chunks", status.get("total_chunks", 0), "Vector entries")
    metric_card(cols[1], "Documents", len(docs), "Uploaded sources")
    metric_card(cols[2], "Dimension", 384, "Embedding size")
    if st.button("Reset RAG Index", use_container_width=True):
        try:
            reset_rag_index_api()
            st.success("RAG index reset.")
            st.rerun()
        except Exception as exc:
            st.error(str(exc))

card_open("📚 Teacher Documents", "Upload reference material for retrieval-augmented evaluation.")
upload_col, retrieve_col = st.columns([1, 1], gap="large")

with upload_col:
    muted_label("📎 Reference Document")
    teacher_file = st.file_uploader(
        "Teacher document",
        type=["txt", "md", "pdf", "png", "jpg", "jpeg", "tif", "tiff", "bmp", "webp"],
        key="teacher_doc",
        label_visibility="collapsed",
    )
    chunk_size = st.slider("Chunk size", 300, 2500, 900, step=100)
    overlap = st.slider("Overlap", 0, 400, 120, step=20)
    if st.button("Index Document", type="primary", use_container_width=True):
        if teacher_file is None:
            st.error("Upload a teacher document first.")
        else:
            with st.spinner("Extracting, embedding, and indexing..."):
                try:
                    index_result = index_teacher_document(teacher_file, chunk_size, overlap)
                except Exception as exc:
                    st.error(str(exc))
                else:
                    st.success(f"Indexed {index_result['chunks_added']} chunks.")
                    st.json(index_result)

with retrieve_col:
    muted_label("🔎 Retrieval Query")
    query = st.text_area("Query", height=150, label_visibility="collapsed")
    top_k = st.slider("Results", 1, 10, 5)
    if st.button("Retrieve Context", use_container_width=True):
        if not query.strip():
            st.error("Enter a query first.")
        else:
            try:
                results = retrieve_rag_context_api(query=query, top_k=top_k)
            except Exception as exc:
                st.error(str(exc))
                results = []
            render_retrieval_results(results)
card_close()

card_open("📡 RAG Index Status", "Current in-memory retrieval index.")
render_rag_status()
card_close()
