"""
app/uploads.py
--------------
Saving uploaded files to temporary paths with a size limit (MAX_UPLOAD_MB).
"""

from __future__ import annotations

import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile

from fastapi import HTTPException, UploadFile


def save_upload(file: UploadFile, suffix: str) -> Path:
    """Copy an upload to a temp file. Raises 413 when it exceeds MAX_UPLOAD_MB."""
    from config import get_settings

    max_mb = get_settings().max_upload_mb
    limit = max_mb * 1024 * 1024
    if file.size is not None and file.size > limit:
        raise HTTPException(status_code=413, detail=f"File is larger than {max_mb} MB.")
    with NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
        shutil.copyfileobj(file.file, temp_file)
        path = Path(temp_file.name)
    if path.stat().st_size > limit:
        path.unlink()
        raise HTTPException(status_code=413, detail=f"File is larger than {max_mb} MB.")
    return path


def upload_suffix(file: UploadFile) -> str:
    suffix = Path(file.filename or "").suffix.lower()
    if not suffix:
        raise HTTPException(status_code=400, detail="Uploaded file must have an extension.")
    return suffix
