import sys

from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from config import TOP_K
from generation.llm import get_llm
from retrieval.retrieve import get_retriever


class RagAnswer(BaseModel):
    answer: str = Field(description="The answer, with no source citations in the text.")
    used_chunks: list[int] = Field(
        description="Numbers of the context chunks the answer is based on. Empty if the answer was not found."
    )


prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You answer questions using only the context below, which comes from the user's PDF documents. "
            "If the context does not contain the answer, say you could not find it in the documents "
            "and return no chunk numbers. Do not use outside knowledge. Tables appear as Markdown. "
            "Write the answer in Markdown: short sentences, **bold** for key values, and when the answer "
            "compares or lists several values taken from a table in the context, add a small Markdown table "
            "with only the relevant rows and columns. Do not mention file names, pages or chunk numbers in "
            "the answer; report the chunks you relied on in used_chunks only.\n\n"
            "Context:\n{context}",
        ),
        ("human", "{question}"),
    ]
)


def format_context(docs: list[Document]) -> str:
    return "\n\n".join(f"[Chunk {number}]\n{doc.page_content}" for number, doc in enumerate(docs, start=1))


def answer_question(question: str, k: int = TOP_K, api_key: str | None = None) -> dict:
    """Retrieve the top-k chunks, then have the LLM answer from them.

    Returns {"answer": str, "sources": ["file.pdf, page 1", ...],
             "citations": [{"source", "page", "excerpt"}, ...], "retrieved": int}
    where sources and citations list only the chunks the answer was based on (citations is the
    same information as sources, plus the chunk text, in a form that is easy to use in code),
    and retrieved is how many chunks were looked at.
    """
    docs = get_retriever(k).invoke(question)
    if not docs:
        return {"answer": "No documents have been ingested yet.", "sources": [], "citations": [], "retrieved": 0}

    chain = prompt | get_llm(api_key).with_structured_output(RagAnswer)
    result: RagAnswer = chain.invoke({"context": format_context(docs), "question": question})

    sources: list[str] = []
    citations: list[dict] = []
    for number in result.used_chunks:
        if 1 <= number <= len(docs):
            metadata = docs[number - 1].metadata
            source = f"{metadata['source']}, page {metadata['page']}"
            if source not in sources:
                sources.append(source)
                citations.append(
                    {"source": metadata["source"], "page": metadata["page"], "excerpt": docs[number - 1].page_content}
                )
    return {"answer": result.answer.strip(), "sources": sources, "citations": citations, "retrieved": len(docs)}


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or input("Question: ")
    result = answer_question(question)
    print(f"\n{result['answer']}\n")
    print("Sources:", "; ".join(result["sources"]) or "none")
