import re
import shutil
import tempfile
import threading
from pathlib import Path

from fastapi import HTTPException, UploadFile

from config import MAX_UPLOAD_MB, PDF_DIR
from database_ingestion.ingest_db import ingest_file
from database_ingestion.vector_store import get_vector_store

MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
# Chroma and the embedding model are shared, so only one file is ingested at a time.
ingest_lock = threading.Lock()


def safe_filename(name: str | None) -> str:
    """Keep only the file name (no folders) and replace unusual characters."""
    clean = re.sub(r"[^A-Za-z0-9._ -]", "_", Path(name or "").name).strip(" .")
    if not clean.lower().endswith(".pdf") or len(clean) <= len(".pdf"):
        raise HTTPException(status_code=400, detail="Only .pdf files are accepted.")
    return clean


async def save_upload(file: UploadFile, destination: Path) -> None:
    """Stream the upload to disk, enforcing the size limit and checking it is really a PDF."""
    size = 0
    with open(destination, "wb") as out:
        while block := await file.read(1024 * 1024):
            if size == 0 and not block.startswith(b"%PDF"):
                raise HTTPException(status_code=400, detail="File content is not a PDF.")
            size += len(block)
            if size > MAX_UPLOAD_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail=f"File is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
                )
            out.write(block)
    if size == 0:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")


def ingest_upload(path: Path, force: bool) -> dict:
    with ingest_lock:
        return ingest_file(path, get_vector_store(), force)


def ingest_pdf_file(src: Path, filename: str, force: bool = False) -> dict:
    """Ingest a PDF that is already on disk under the given (safe) file name.

    The file name becomes the chunks' `source`, so the PDF is copied to a temp folder under that
    name first. It is moved into the documents folder only once it is actually in the database.
    """
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir) / filename
        shutil.copyfile(src, temp_path)
        result = ingest_upload(temp_path, force)
        if result["status"] in ("stored", "updated"):
            PDF_DIR.mkdir(parents=True, exist_ok=True)
            shutil.move(temp_path, PDF_DIR / filename)
    return result
