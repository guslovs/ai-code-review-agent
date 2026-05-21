"""ChromaDB query interface — one retriever per collection."""

import os
from functools import lru_cache

from langchain_community.vectorstores import Chroma
from langchain_openai import OpenAIEmbeddings
from langsmith import traceable

EMBEDDING_MODEL = "text-embedding-3-small"


@lru_cache(maxsize=3)
def _get_collection(collection_name: str, persist_directory: str) -> Chroma:
    """Load a ChromaDB collection from disk and cache the handle.

    Uses lru_cache so the index is read from disk once per collection per
    process rather than on every retrieve call.

    Args:
        collection_name: Name of the ChromaDB collection to load.
        persist_directory: Directory where ChromaDB data is persisted.

    Returns:
        A LangChain Chroma instance ready for similarity search.

    Raises:
        RuntimeError: If the collection does not exist (ingest not yet run).
    """
    embeddings = OpenAIEmbeddings(model=EMBEDDING_MODEL)
    try:
        collection = Chroma(
            collection_name=collection_name,
            persist_directory=persist_directory,
            embedding_function=embeddings,
        )
        # Probe the collection to confirm it exists and has documents.
        if collection._collection.count() == 0:
            raise RuntimeError(
                f"Collection '{collection_name}' is empty. "
                "Run `python -m src.rag.ingest` first."
            )
    except Exception as exc:
        if isinstance(exc, RuntimeError):
            raise
        raise RuntimeError(
            f"Failed to load collection '{collection_name}' from '{persist_directory}'. "
            "Run `python -m src.rag.ingest` first."
        ) from exc

    return collection


@traceable(name="retrieve", metadata={"pipeline": "rag_retrieval"})
def retrieve(query: str, collection_name: str, k: int = 3) -> list[dict]:
    """Query a ChromaDB collection and return the top-k chunks with scores.

    Each agent calls this with its own collection name. Results are plain
    dicts so callers have no dependency on LangChain Document internals.

    Args:
        query: Natural language query to embed and search with.
        collection_name: One of 'owasp_security', 'python_style', 'bug_patterns'.
        k: Number of chunks to return. Defaults to 3.

    Returns:
        List of dicts with keys:
            - content (str): The chunk text.
            - source (str): Collection name stored in chunk metadata.
            - score (float): Cosine similarity score between 0 and 1.
        Returns an empty list if no results are found.
    """
    persist_directory = os.environ.get("CHROMA_PERSIST_DIRECTORY", "./chroma_db")
    collection = _get_collection(collection_name, persist_directory)

    results = collection.similarity_search_with_relevance_scores(query, k=k)

    return [
        {
            "content": doc.page_content,
            "source": doc.metadata.get("source", collection_name),
            "score": round(score, 4),
        }
        for doc, score in results
    ]
