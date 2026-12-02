"""
frontend/components/jobs.py
---------------------------
Start a background job and follow it with a live progress panel.

The panel polls the job every two seconds in a Streamlit fragment, so the rest
of the page stays usable (and the job keeps running if the page is closed).
When the job ends, `on_done(job)` renders its results.
"""

from __future__ import annotations

from typing import Callable, Optional

import requests
import streamlit as st

from frontend.api import BACKEND, api, error_detail

_ACTIVE = ("queued", "running")


def start_job(path: str, key: str, **request_kwargs) -> Optional[dict]:
    """POST to a job endpoint and remember the job under `key`."""
    try:
        resp = api.post(f"{BACKEND}{path}", timeout=300, **request_kwargs)
    except requests.RequestException as exc:
        st.error(f"Cannot reach the backend: {exc}")
        return None
    if resp.status_code != 202:
        st.error(f"Error ({resp.status_code}): {error_detail(resp)}")
        return None
    job = resp.json()
    st.session_state[key] = job["id"]
    st.session_state.pop(f"{key}__finished", None)
    return job


def job_panel(key: str, on_done: Callable[[dict], None]) -> None:
    """Show progress for the job stored under `key`; render results when it ends."""
    job_id = st.session_state.get(key)
    if not job_id:
        return
    if st.session_state.get(f"{key}__finished") == job_id:
        _render_finished(job_id, on_done)
        return

    @st.fragment(run_every="2s")
    def poll() -> None:
        try:
            resp = api.get(f"{BACKEND}/api/jobs/{job_id}", params={"include_result": False}, timeout=15)
        except requests.RequestException as exc:
            st.warning(f"Waiting for the backend… ({exc})")
            return
        if resp.status_code != 200:
            st.error(error_detail(resp))
            st.session_state.pop(key, None)
            return
        job = resp.json()
        if job["status"] not in _ACTIVE:
            st.session_state[f"{key}__finished"] = job_id
            st.rerun()
        progress = job["progress"]
        label = "Waiting for a worker…" if job["status"] == "queued" else (
            f"{job.get('label') or 'Job'}: {progress['done']} of {progress['total']} done")
        if job.get("cancel_requested"):
            label += " (stopping after the current item)"
        st.progress(min(progress["percent"], 100) / 100, text=label)
        st.caption("This runs in the background; you can leave this page and come back.")
        if not job.get("cancel_requested") and st.button("Cancel job", key=f"{key}__cancel"):
            api.post(f"{BACKEND}/api/jobs/{job_id}/cancel", timeout=15)

    poll()


def _render_finished(job_id: str, on_done: Callable[[dict], None]) -> None:
    try:
        resp = api.get(f"{BACKEND}/api/jobs/{job_id}", timeout=60)
    except requests.RequestException as exc:
        st.error(f"Cannot reach the backend: {exc}")
        return
    if resp.status_code != 200:
        st.error(error_detail(resp))
        return
    job = resp.json()
    if job["status"] == "completed":
        on_done(job)
    elif job["status"] == "cancelled":
        st.warning("The job was cancelled.")
        if job.get("result"):
            on_done(job)
    else:
        st.error(f"The job failed: {job.get('error') or 'unknown error'}")
