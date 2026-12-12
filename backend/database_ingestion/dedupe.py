import hashlib
from pathlib import Path

from langchain_chroma import Chroma

from config import CHUNK_OVERLAP, CHUNK_SIZE


def fingerprint(path: Path) -> str:
    """Hash of the file's bytes plus the chunking settings.

    Same bytes under any filename give the same fingerprint (a duplicate file).
    Changing the chunk size or overlap changes it too, so an unchanged PDF is
    re-ingested with the new settings instead of being skipped with stale chunks.
    """
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    digest.update(f"|chunk_size={CHUNK_SIZE}|chunk_overlap={CHUNK_OVERLAP}".encode())
    return digest.hexdigest()


def find_by_fingerprint(vector_store: Chroma, file_fingerprint: str) -> str | None:
    """Source filename of an already stored file with this fingerprint, else None."""
    found = vector_store.get(where={"fingerprint": file_fingerprint}, limit=1, include=["metadatas"])
    return found["metadatas"][0]["source"] if found["ids"] else None


def source_exists(vector_store: Chroma, source: str) -> bool:
    return bool(vector_store.get(where={"source": source}, limit=1)["ids"])


def remove_source(vector_store: Chroma, source: str) -> None:
    """Delete every chunk of a file, so an edited PDF that got shorter leaves no stale chunks."""
    vector_store.delete(where={"source": source})
