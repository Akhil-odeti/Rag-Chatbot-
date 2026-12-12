"""Central settings for the RAG chatbot. Change values here; no other file needs editing.

The OpenAI API key is not stored here. Put OPENAI_API_KEY in the .env file in the project root.
"""
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = BACKEND_DIR.parent

# --- Paths (anchored to the project folders, so the working directory does not matter) ---
FRONTEND_DIR = ROOT_DIR / "frontend"  # the chat page served at /chat/
DATA_DIR = ROOT_DIR / "data"  # runtime data; never committed to git
PDF_DIR = DATA_DIR / "documents"  # PDFs read by ingest_db.py; uploads are saved here
PERSIST_DIR = str(DATA_DIR / "chroma_db")  # where Chroma keeps its data on disk
ENV_FILE = ROOT_DIR / ".env"  # holds OPENAI_API_KEY

# --- PDF extraction ---
TABLE_MAX_CHARS = 600  # tables longer than this are split into row groups that repeat the header
MARGIN_RATIO = 0.08  # top/bottom share of a page searched for repeated headers, footers, page numbers

# --- Chunking ---
# Changing these makes already ingested PDFs count as changed, so the next ingest re-processes them.
CHUNK_SIZE = 650
CHUNK_OVERLAP = 150

# --- Embeddings ---
EMBEDDING_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_DIM = 384  # all-MiniLM-L6-v2 outputs 384; a smaller value would truncate the vectors

# --- Vector database (Chroma) ---
COLLECTION_NAME = "pdf_collection"
# The distance metric ("space") and ef_construction are fixed when a collection is created.
# After changing them, delete the chroma_db folder and ingest again.
HNSW_CONFIG = {"space": "cosine", "ef_construction": 200, "ef_search": 100}

# --- Retrieval and answer generation ---
TOP_K = 10 # chunks retrieved per question
LLM_MODEL = "gpt-4.1-mini"
LLM_TEMPERATURE = 0  # 0 keeps answers close to the retrieved text

# --- Upload endpoint ---
MAX_UPLOAD_MB = 50
