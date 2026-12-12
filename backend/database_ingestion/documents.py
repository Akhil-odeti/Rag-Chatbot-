from langchain_chroma import Chroma

from database_ingestion.vector_store import get_vector_store


def list_documents(vector_store: Chroma | None = None) -> list[dict]:
    """Every ingested PDF with its page and chunk counts, sorted by file name."""
    store = vector_store or get_vector_store()
    metadatas = store.get(include=["metadatas"])["metadatas"]

    documents: dict[str, dict] = {}
    for metadata in metadatas:
        entry = documents.setdefault(metadata["source"], {"source": metadata["source"], "chunks": 0, "pages": set()})
        entry["chunks"] += 1
        entry["pages"].add(metadata["page"])

    return [
        {"source": entry["source"], "pages": len(entry["pages"]), "chunks": entry["chunks"]}
        for entry in sorted(documents.values(), key=lambda e: e["source"].lower())
    ]
