from pydantic import BaseModel, Field

from config import TOP_K


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=TOP_K, ge=1, le=20, description="Number of chunks to retrieve")


class Citation(BaseModel):
    source: str
    page: int
    excerpt: str = Field(description="Text of the chunk the answer used")


class AskResponse(BaseModel):
    answer: str
    sources: list[str] = Field(description='Chunks the answer is based on, e.g. "report.pdf, page 1"')
    citations: list[Citation] = Field(default_factory=list, description="The same sources, with the chunk text")
    retrieved: int = Field(default=0, description="How many chunks were retrieved before picking the ones used")


class DocumentInfo(BaseModel):
    source: str
    pages: int
    chunks: int


class DocumentsResponse(BaseModel):
    documents: list[DocumentInfo]
