
# Document Assistant: a RAG chatbot for PDFs

Upload PDF documents and ask questions about them in plain language. Every answer comes with the file and page it was taken from, and you can open the original PDF at that page with one click.

Built with FastAPI, ChromaDB, sentence-transformers and OpenAI. The chat page is plain HTML, CSS and JavaScript, with no frontend build step.

## Features

- **Careful PDF extraction** with PyMuPDF. Paragraphs are rebuilt from wrapped lines, headings and lists are kept, tables become Markdown, two-column pages are read in the right order, and repeated headers, footers and page numbers are removed.
- **Page-level citations.** Each chunk keeps its source file name and page number. The answer lists only the chunks it actually used, and the text of each one is shown in a Sources panel.
- **Duplicate protection.** A file is fingerprinted by its content, so the same PDF uploaded twice, or under a different name, is skipped. Uploading an edited version under the same name replaces the old one.
- **Local embeddings.** `all-MiniLM-L6-v2` runs on your machine and uses the GPU when one is available.
- **Cosine-similarity search** in ChromaDB, returning the top 5 chunks by default.
- **Grounded answers.** The model is told to answer only from the retrieved text, and to say so when the documents don't contain the answer.
- **A clean chat page** with drag-and-drop upload, a documents list, and tables rendered inside answers.
- **A REST API** with interactive docs, so you can use it without the page.

## How it works

```
 PDF upload
    |
    v
 Extract text and tables (PyMuPDF)  ->  split into chunks (650 characters, 150 overlap)
    |
    v
 Embed each chunk (all-MiniLM-L6-v2, 384 dimensions)  ->  store in ChromaDB with file name and page

 Question
    |
    v
 Embed the question  ->  top 10 similar chunks  ->  OpenAI model writes the answer from them
    |
    v
 Answer + the chunks it used (file, page, text)
```

## Tech stack

| Part | Technology |
|---|---|
| API | FastAPI, Uvicorn |
| PDF extraction | PyMuPDF |
| Chunking | LangChain text splitters |
| Embeddings | sentence-transformers `all-MiniLM-L6-v2` (PyTorch) |
| Vector database | ChromaDB (cosine similarity, HNSW index) |
| Answer generation | OpenAI `gpt-4.1-mini` through LangChain |
| Frontend | HTML, CSS and vanilla JavaScript |

## Project structure

```
.
├── backend/                     All Python code
│   ├── app.py                   FastAPI app: routes, and serves the frontend and PDFs
│   ├── config.py                Every setting in one place
│   ├── requirements.txt         Python dependencies
│   ├── endpoints/               API request/response models and upload helpers
│   ├── extraction_embedding/    PDF extraction and chunking, embedding model
│   ├── database_ingestion/      ChromaDB setup, duplicate detection, ingestion
│   ├── retrieval/               Similarity search over the stored chunks
│   └── generation/              Prompt, OpenAI client and answer building
├── frontend/                    The chat page
│   ├── index.html
│   ├── css/styles.css
│   └── js/app.js
├── data/                        Created at runtime, not committed to git
│   ├── documents/               Uploaded PDFs
│   └── chroma_db/               The vector database
├── .env.example                 Template for your API key
└── README.md
```
## Demo 

https://github.com/user-attachments/assets/7a377e72-d836-4729-afc6-79827ecabe14

## Getting started

### Requirements

- Python 3.11
- An [OpenAI API key](https://platform.openai.com/api-keys)
- Optional: an NVIDIA GPU for faster embeddings. The app also runs on CPU.

### 1. Clone and create a virtual environment

```bash
git clone https://github.com/<your-username>/<your-repo>.git
cd <your-repo>

python -m venv .venv
# Windows (PowerShell):  .venv\Scripts\Activate.ps1
# Windows (cmd):         .venv\Scripts\activate.bat
# macOS / Linux:         source .venv/bin/activate
```

### 2. Install the dependencies

```bash
pip install -r backend/requirements.txt
```

`requirements.txt` installs the CUDA 12.6 build of PyTorch (about 2.6 GB). For a CPU-only install, delete the `--extra-index-url` and `torch==…` lines at the top of that file, run `pip install torch`, and then run the command above.

If pip stops with a `MemoryError` while downloading PyTorch, add `--no-cache-dir`.

### 3. Add your API key

The easiest way is to start the app (step 4) and paste your key into the **API key** dialog that opens on your first visit. Change it any time with the key icon in the left strip or the **API key** button in the header. The key is saved in your browser only and sent to your own server with each question; the server never stores it.

Or set it for the whole server instead:

```bash
cp .env.example .env        # Windows: copy .env.example .env
```

Open `.env` and set `OPENAI_API_KEY` to your key. The `.env` file is git-ignored, so the key is never committed. A key entered in the page takes priority over the one in `.env`.

### 4. Run it

```bash
cd backend
uvicorn app:app --reload
```

Open **http://127.0.0.1:8000** for the chat page, or **http://127.0.0.1:8000/docs** for the interactive API docs.

The first start downloads the embedding model (about 90 MB). Run every command in this README from the `backend/` folder.

## Using it

### In the browser

1. Click the paperclip, or drag one or more PDFs onto the page.
2. Wait for the confirmation that each file is stored.
3. Ask a question and press Enter. Click a source to open the PDF at that page.

The icons on the left switch between the chat and the documents list. "New chat" clears the conversation.

### From the command line

All of these run from the `backend/` folder:

```bash
# Ingest every PDF in data/documents (--force re-processes files that are already stored)
python -m database_ingestion.ingest_db

# Preview what the extractor produces for those PDFs, without storing anything
python -m extraction_embedding.ingest_pdf

# Search only, no answer generation
python -m retrieval.retrieve "your question"

# Full question answering
python -m generation.answer "your question"
```

### API

| Method and path | Purpose |
|---|---|
| `POST /upload` | Upload a PDF (multipart field `file`). Add `?force=true` to re-process a file that is already stored. |
| `POST /ask` | Ask a question. |
| `GET /documents` | List stored documents with page and chunk counts. |
| `GET /files/{name}.pdf` | Download or view a stored PDF. Add `#page=3` to open a page. |
| `GET /health` | Health check. |

```bash
curl -F "file=@my_document.pdf" http://127.0.0.1:8000/upload

curl -X POST http://127.0.0.1:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "What are the key findings?", "top_k": 5}'
```

`/ask` returns:

```json
{
  "answer": "…",
  "sources": ["my_document.pdf, page 3"],
  "citations": [{ "source": "my_document.pdf", "page": 3, "excerpt": "…" }],
  "retrieved": 5
}
```

`top_k` is optional (1 to 20, default 5). `retrieved` is how many chunks were searched, and `citations` holds only the ones the answer used.

Upload results are `stored`, `updated`, or `skipped` (with a reason such as an unchanged file or a duplicate of another file). Errors: `400` for a file that is not a PDF, `413` for a file over the size limit, `422` for a PDF with no extractable text, `503` when the API key is missing.

## Configuration

Everything is in [backend/config.py](backend/config.py).

| Setting | Default | What it does |
|---|---|---|
| `CHUNK_SIZE`, `CHUNK_OVERLAP` | 650, 150 | Chunk length and overlap, in characters. |
| `TABLE_MAX_CHARS` | 600 | Longer tables are split into row groups that each repeat the header row. |
| `MARGIN_RATIO` | 0.08 | Share of the page top and bottom searched for repeated headers and footers. |
| `EMBEDDING_MODEL_NAME`, `EMBEDDING_DIM` | MiniLM-L6-v2, 384 | Embedding model and vector size. |
| `HNSW_CONFIG` | cosine, 200, 100 | Distance metric and index settings. |
| `TOP_K` | 5 | Chunks retrieved per question. |
| `LLM_MODEL`, `LLM_TEMPERATURE` | `gpt-4.1-mini`, 0 | Model used to write answers. |
| `MAX_UPLOAD_MB` | 50 | Largest accepted upload. |

Some changes need a re-ingest:

- **Chunk size or overlap:** stored files are re-processed on the next ingest.
- **Distance metric, index settings, embedding model or dimension:** these are fixed when the collection is created. Delete `data/chroma_db` and ingest again.

## Limitations

- **Digital PDFs only.** Scanned pages have no text layer and there is no OCR. They are reported and skipped.
- **Borderless tables** (no ruling lines) are usually read as plain text, and a table that continues onto the next page is treated as two tables.
- **Unusual layouts**, such as forms and text boxes, may be read in the wrong order.
- **Single process.** ChromaDB's local storage should be opened by one process at a time, so don't run the command-line ingest while the server is running.
- **No authentication.** Run it locally or on a trusted network. Put a login in front of it before exposing it to the internet.
- The chat starter questions in `frontend/index.html` are examples. Replace them with questions that fit your documents.

## Troubleshooting

| Problem | Fix |
|---|---|
| `No OpenAI API key` | Enter it in the page (key icon), or create `.env` in the project root (not in `backend/`) from `.env.example`. |
| Answers fail with an authentication error | Re-enter the key in the page (key icon), or check `.env` and restart the server. |
| `No module named …` when starting | Activate the virtual environment, and run `uvicorn` from the `backend/` folder. |
| `torch.cuda.is_available()` is `False` | You installed the CPU build of PyTorch, or the CUDA build does not match your driver. The app still works on CPU. |
| A PDF is reported as "no text extracted" | It is probably a scan. Run OCR on it first. |
| Changed settings have no effect on stored files | See the re-ingest notes under Configuration. |
