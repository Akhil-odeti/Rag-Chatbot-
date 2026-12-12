import sys

from langchain_core.retrievers import BaseRetriever

from config import TOP_K
from database_ingestion.vector_store import get_vector_store


def get_retriever(k: int = TOP_K) -> BaseRetriever:
    return get_vector_store().as_retriever(
        search_type="similarity",
        search_kwargs={"k": k},
    )


def retrieve(question: str, k: int = TOP_K) -> None:
    docs = get_retriever(k).invoke(question)
    if not docs:
        print("No results. Run ingest_db.py first.")
        return
    for rank, doc in enumerate(docs, start=1):
        print(f"\n#{rank} [{doc.metadata['source']} | page {doc.metadata['page']}]")
        print(doc.page_content)


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or input("Question: ")
    retrieve(question)
