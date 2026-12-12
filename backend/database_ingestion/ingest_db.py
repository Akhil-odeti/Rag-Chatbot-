import sys
from pathlib import Path

from langchain_chroma import Chroma

from database_ingestion.dedupe import fingerprint, find_by_fingerprint, remove_source, source_exists
from config import COLLECTION_NAME, PDF_DIR
from extraction_embedding.ingest_pdf import load_pdf, splitter
from database_ingestion.vector_store import get_vector_store


def ingest_file(path: Path, vector_store: Chroma, force: bool = False) -> dict:
    """Extract, chunk, embed and store one PDF. Returns what happened.

    The result has "status" ("stored", "updated" or "skipped"), a "reason" when skipped,
    and "pages" / "chunks" counts when something was stored.
    """
    file_print = fingerprint(path)

    # Same content already stored? Skip before doing any extraction or embedding.
    # --force re-ingests a file under its own name, but never stores a second copy.
    owner = find_by_fingerprint(vector_store, file_print)
    if owner and owner != path.name:
        return {"status": "skipped", "reason": f"duplicate of {owner}"}
    if owner and not force:
        return {"status": "skipped", "reason": "already ingested, unchanged"}

    pages = load_pdf(path)
    chunks = splitter.split_documents(pages)
    if not chunks:
        return {"status": "skipped", "reason": "no text extracted"}

    chunk_counts: dict[int, int] = {}
    ids = []
    for chunk in chunks:
        page = chunk.metadata["page"]
        index = chunk_counts.get(page, 0)
        chunk_counts[page] = index + 1
        chunk.metadata["fingerprint"] = file_print
        ids.append(f"{path.name}-p{page}-c{index}")

    # Same filename but different content (an edited PDF): replace the old chunks.
    had_old_version = source_exists(vector_store, path.name)
    if had_old_version:
        remove_source(vector_store, path.name)

    vector_store.add_documents(documents=chunks, ids=ids)
    return {
        "status": "updated" if had_old_version else "stored",
        "pages": len(pages),
        "chunks": len(chunks),
    }


def ingest(pdf_dir: Path = PDF_DIR, force: bool = False) -> None:
    vector_store = get_vector_store()

    pdf_paths = sorted(pdf_dir.glob("*.pdf"))
    if not pdf_paths:
        raise SystemExit(f"No PDFs found in {pdf_dir}.")

    stored = skipped = 0
    for path in pdf_paths:
        result = ingest_file(path, vector_store, force)
        if result["status"] == "skipped":
            print(f"{path.name}: skipped ({result['reason']})")
            skipped += 1
        else:
            print(f"{path.name}: {result['status']} ({result['pages']} pages -> {result['chunks']} chunks)")
            stored += 1

    count = vector_store._collection.count()
    print(f"Done. {stored} file(s) ingested, {skipped} skipped. "
          f"Collection '{COLLECTION_NAME}' holds {count} chunks.")


if __name__ == "__main__":
    ingest(force="--force" in sys.argv)
