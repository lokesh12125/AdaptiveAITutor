"""
frontend/pages/4_Teacher_Documents.py
-------------------------------------
Teacher reference documents, organised into collections (e.g. one per course).
Documents in a collection are retrieved as grading context for evaluations
that select that collection, and are kept on disk across restarts.
"""
import sys as _sys
from pathlib import Path as _Path
_root = str(_Path(__file__).resolve().parent.parent.parent)
if _root not in _sys.path:
    _sys.path.insert(0, _root)

import re
from html import escape

import requests
import streamlit as st

from frontend.api import BACKEND, error_detail, fetch_collections
from frontend.api import api
from frontend.components.ui import kpi_card, styled_card

_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


def render() -> None:
    st.markdown(
        """
        <div class="hero" style="padding: 24px 32px;">
            <div class="hero-kicker">Knowledge Base</div>
            <h1 style="font-size: 1.8rem;">📚 Teacher Documents</h1>
            <p>Upload reference material into a collection (for example, one per course).
            When an answer is evaluated with that collection selected, the most relevant passages
            are given to the grader as extra context.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    collection = _collection_picker()
    rag_status = _get_rag_status(collection)
    doc_list = _get_documents(collection)

    c1, c2, c3 = st.columns(3)
    kpi_card(c1, "📚", "Documents", len(rag_status.get("documents", [])), f"in '{collection}'", "purple")
    kpi_card(c2, "🧩", "Total Chunks", rag_status.get("total_chunks", 0), "saved to disk", "blue")
    kpi_card(c3, "📐", "Dimension", rag_status.get("embedding_dimension", "-"), "embedding size", "green")

    st.markdown("")
    left_col, right_col = st.columns([3, 2])

    with left_col:
        with styled_card("📤 Upload Reference Document", f"Indexed into collection '{collection}'"):
            uploaded_file = st.file_uploader(
                "Choose a file",
                type=["pdf", "txt", "md", "png", "jpg", "jpeg"],
                help="Supported: PDF, TXT, Markdown, PNG, JPG",
                key="teacher_upload",
            )
            chunk_size = st.slider("Chunk Size (characters)", 200, 3000, 900, step=100)
            overlap = st.slider("Overlap (characters)", 0, 500, 120, step=20)

            if st.button("📤 Upload & Index", disabled=not uploaded_file, use_container_width=True):
                _upload(uploaded_file, collection, chunk_size, overlap)

    with right_col:
        with styled_card("🔍 Test Retrieval", "Preview what the grader would receive for a query"):
            query = st.text_input("Test query", placeholder="e.g., explain photosynthesis")
            top_k = st.slider("Results to return", 1, 10, 3)
            if st.button("🔎 Search", key="test_rag", use_container_width=True) and query:
                _preview_retrieval(query, top_k, collection)

    if doc_list:
        with styled_card("📋 Indexed Documents", f"{len(doc_list)} document(s) in '{collection}'"):
            for doc in doc_list:
                _render_document_row(doc, collection)

    st.markdown("")
    with st.expander("⚙️ Collection Management"):
        st.warning(f"Resetting removes every document in '{collection}' from disk. Other collections are not affected.")
        confirm = st.checkbox(f"I understand, reset '{collection}'", key="confirm_reset")
        if st.button("🗑️ Reset Collection", type="secondary", disabled=not confirm):
            try:
                resp = api.delete(f"{BACKEND}/rag/reset", params={"collection": collection}, timeout=30)
                if resp.status_code == 200:
                    st.success(f"Collection '{collection}' reset.")
                    st.rerun()
                else:
                    st.error(f"Error ({resp.status_code}): {error_detail(resp)}")
            except requests.RequestException as exc:
                st.error(f"Error: {exc}")


def _collection_picker() -> str:
    data = fetch_collections()
    names = [c["name"] for c in data.get("collections", [])] or [data.get("default", "default")]
    new_label = "➕ New collection…"

    col_a, col_b = st.columns([2, 3])
    with col_a:
        choice = st.selectbox("Collection", names + [new_label], key="docs_collection")
    if choice != new_label:
        return choice

    with col_b:
        raw = st.text_input("New collection name", placeholder="e.g. biology-101", key="new_collection")
    name = raw.strip().lower().replace(" ", "-")
    if not name:
        st.info("Enter a name for the new collection, then upload a document into it.")
        st.stop()
    if not _NAME_RE.match(name):
        st.error("Use 1-64 lowercase letters, digits, '-' or '_'.")
        st.stop()
    return name


def _upload(uploaded_file, collection: str, chunk_size: int, overlap: int) -> None:
    with st.spinner("Processing and indexing document..."):
        try:
            files = {"file": (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type)}
            resp = api.post(
                f"{BACKEND}/teacher-documents/upload",
                files=files,
                params={"collection": collection, "chunk_size": chunk_size, "overlap": overlap},
                timeout=300,
            )
        except requests.RequestException as exc:
            st.error(f"Cannot reach the backend: {exc}")
            return

    if resp.status_code != 200:
        st.error(f"Error ({resp.status_code}): {error_detail(resp)}")
        return
    result = resp.json()
    if result.get("duplicate"):
        st.info("This document is already indexed in this collection; nothing was added.")
    else:
        st.success(
            f"✅ Indexed into '{result.get('collection')}': {result.get('chunks_added', 0)} chunks, "
            f"{result.get('characters_extracted', 0)} characters extracted"
        )
    st.rerun()


def _preview_retrieval(query: str, top_k: int, collection: str) -> None:
    try:
        resp = api.post(
            f"{BACKEND}/rag/retrieve",
            json={"query": query, "top_k": top_k, "collection": collection},
            timeout=30,
        )
    except requests.RequestException as exc:
        st.error(f"Error: {exc}")
        return
    if resp.status_code != 200:
        st.error(f"Error ({resp.status_code}): {error_detail(resp)}")
        return
    results = resp.json().get("results", [])
    if not results:
        st.info("No results. Upload documents to this collection first.")
    for r in results:
        st.markdown(
            f"""<div class="soft-callout" style="margin-bottom:8px;">
                <b>Rank {r.get('rank', '-')}</b> · Score: {r.get('score', 0):.4f} · 📄 {escape(str(r.get('source', '')))}<br>
                <span style="font-size:0.85rem; color:var(--subtext);">{escape(str(r.get('text', ''))[:200])}...</span>
            </div>""",
            unsafe_allow_html=True,
        )


def _render_document_row(doc: dict, collection: str) -> None:
    created = doc.get("created_at", "") or ""
    if len(created) > 16:
        created = created[:16].replace("T", " ")

    info_col, action_col = st.columns([6, 1])
    with info_col:
        st.markdown(
            f"""<div class="file-row">
                <div>
                    <div class="file-name">📄 {escape(str(doc.get('filename', 'unknown')))}</div>
                    <div class="file-meta">
                        {doc.get('chunk_count', 0)} chunks ·
                        {doc.get('characters_extracted', 0)} chars ·
                        {escape(str(doc.get('file_type', '') or ''))} ·
                        {created}
                    </div>
                </div>
                <span class="status-pill">{escape(str(doc.get('status', 'indexed')))}</span>
            </div>""",
            unsafe_allow_html=True,
        )
    with action_col:
        if st.button("🗑️", key=f"del_{doc.get('id')}", help="Remove this document"):
            try:
                resp = api.delete(
                    f"{BACKEND}/teacher-documents/{doc.get('id')}",
                    params={"collection": collection},
                    timeout=30,
                )
                if resp.status_code == 200:
                    st.rerun()
                else:
                    st.error(f"Error ({resp.status_code}): {error_detail(resp)}")
            except requests.RequestException as exc:
                st.error(f"Error: {exc}")


def _get_rag_status(collection: str) -> dict:
    try:
        r = api.get(f"{BACKEND}/rag/status", params={"collection": collection}, timeout=10)
        if r.status_code == 200:
            return r.json()
    except requests.RequestException:
        pass
    return {"total_chunks": 0, "documents": []}


def _get_documents(collection: str) -> list:
    try:
        r = api.get(f"{BACKEND}/api/documents", params={"collection": collection, "limit": 100}, timeout=10)
        if r.status_code == 200:
            return r.json().get("documents", [])
    except requests.RequestException:
        pass
    return []
