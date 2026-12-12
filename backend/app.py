import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from config import FRONTEND_DIR, PDF_DIR
from database_ingestion.documents import list_documents
from database_ingestion.vector_store import get_vector_store
from endpoints.ask import AskRequest, AskResponse, DocumentsResponse
from endpoints.upload import ingest_pdf_file, safe_filename, save_upload
from generation.answer import answer_question
from generation.llm import has_server_key
from openai import AuthenticationError

PDF_DIR.mkdir(parents=True, exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_vector_store()  # load the embedding model and open Chroma once, before the first request
    yield


app = FastAPI(title="RAG Chatbot", lifespan=lifespan)


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse("/chat/")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/config", tags=["config"])
def config() -> dict:
    """Whether the server already has an OpenAI key (from .env), so the page knows if it must ask for one."""
    return {"server_key": has_server_key()}


@app.post("/upload", tags=["upload"])
async def upload_pdf(file: UploadFile, force: bool = False) -> dict:
    """Upload a digital PDF: extract text and tables, chunk, embed and store it in Chroma.

    A file whose content is already stored (same file again, or a copy under another name)
    is skipped. A PDF re-uploaded under the same name with new content replaces the old one.
    """
    filename = safe_filename(file.filename)

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir) / "upload.pdf"
        await save_upload(file, temp_path)

        try:
            result = await run_in_threadpool(ingest_pdf_file, temp_path, filename, force)
        except Exception as error:
            raise HTTPException(status_code=500, detail=f"Ingestion failed: {error}") from error

    if result["status"] == "skipped" and result["reason"] == "no text extracted":
        raise HTTPException(
            status_code=422,
            detail="No text could be extracted. The PDF may be a scan (no text layer).",
        )
    return {"filename": filename, **result}


@app.post("/ask", response_model=AskResponse, tags=["ask"])
async def ask(request: AskRequest, x_openai_key: str | None = Header(default=None)) -> AskResponse:
    """Answer a question from the ingested PDFs: retrieve the top chunks, then generate the answer.

    The optional X-OpenAI-Key header carries a key entered in the chat page; it is used for this
    request only and never stored on the server.
    """
    try:
        result = await run_in_threadpool(answer_question, request.question, request.top_k, x_openai_key)
    except RuntimeError as error:  # no key from the page or from .env
        raise HTTPException(status_code=503, detail=str(error)) from error
    except AuthenticationError as error:
        raise HTTPException(
            status_code=401, detail="OpenAI rejected the API key. Check it with the key icon in the chat page."
        ) from error
    except Exception as error:
        raise HTTPException(status_code=500, detail=f"Answer generation failed: {error}") from error
    return AskResponse(**result)


@app.get("/documents", response_model=DocumentsResponse, tags=["documents"])
def documents() -> DocumentsResponse:
    """Every ingested PDF with its page and chunk counts."""
    return DocumentsResponse(documents=list_documents())


# The uploaded PDFs, so a source can be opened at its page (/files/report.pdf#page=3).
app.mount("/files", StaticFiles(directory=PDF_DIR), name="files")

# The chat page (plain HTML, CSS and JS in the frontend/ folder).
app.mount("/chat", StaticFiles(directory=FRONTEND_DIR, html=True), name="chat")
