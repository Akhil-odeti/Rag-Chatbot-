import torch
from langchain_huggingface import HuggingFaceEmbeddings

from config import EMBEDDING_DIM, EMBEDDING_MODEL_NAME as MODEL_NAME


def get_embeddings() -> HuggingFaceEmbeddings:
    device = "cuda" if torch.cuda.is_available() else "cpu"
    return HuggingFaceEmbeddings(
        model_name=MODEL_NAME,
        model_kwargs={"device": device, "truncate_dim": EMBEDDING_DIM},
    )


if __name__ == "__main__":
    embeddings = get_embeddings()
    vector = embeddings.embed_query("dimension check")
    print(f"Model: {MODEL_NAME}")
    print(f"Embedding dimension: {len(vector)}")
