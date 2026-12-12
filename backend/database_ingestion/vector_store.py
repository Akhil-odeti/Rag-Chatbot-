from functools import lru_cache

from langchain_chroma import Chroma

from extraction_embedding.embeddings import get_embeddings

from config import COLLECTION_NAME, HNSW_CONFIG, PERSIST_DIR


@lru_cache(maxsize=1)
def get_vector_store() -> Chroma:
    """Open (or create) the Chroma collection. Used by both ingestion and retrieval.

    Cached so the embedding model is loaded once per process (matters for the API server)."""
    return Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=get_embeddings(),
        persist_directory=PERSIST_DIR,
        collection_configuration={"hnsw": HNSW_CONFIG},
    )
