"""Chunking and embedding pipeline for all three knowledge bases."""

import os
from pathlib import Path

import chromadb
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_community.vectorstores import Chroma
from langchain_openai import OpenAIEmbeddings
from langsmith import traceable

COLLECTIONS: dict[str, str] = {
    "owasp_security": "src/rag/knowledge/owasp_top_10.md",
    "python_style": "src/rag/knowledge/pep8_guide.md",
    "bug_patterns": "src/rag/knowledge/common_bugs.md",
}

CHUNK_SIZE = 500
CHUNK_OVERLAP = 50
EMBEDDING_MODEL = "text-embedding-3-small"
TIKTOKEN_ENCODING = "cl100k_base"


def load_document(path: Path) -> str:
    """Read a knowledge base markdown file and return its text content.

    Args:
        path: Absolute or relative path to the .md file.

    Returns:
        Full text content of the file.

    Raises:
        FileNotFoundError: If the file does not exist at the given path.
    """
    if not path.exists():
        raise FileNotFoundError(
            f"Knowledge base file not found: {path}. "
            "Run from the project root or check COLLECTIONS mapping."
        )
    return path.read_text(encoding="utf-8")


def chunk_document(text: str, source: str) -> list[dict]:
    """Split document text into token-bounded chunks with overlap.

    Uses tiktoken-based splitting so chunk sizes are accurate relative to
    the embedding model's context window rather than raw character counts.

    Args:
        text: Full document text to split.
        source: Collection name to embed in each chunk's metadata.

    Returns:
        List of dicts with keys 'text', 'source', and 'chunk_index'.
    """
    splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
        encoding_name=TIKTOKEN_ENCODING,
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
    )
    texts = splitter.split_text(text)
    return [
        {"text": t, "source": source, "chunk_index": i}
        for i, t in enumerate(texts)
    ]


@traceable(name="embed_and_store", metadata={"pipeline": "rag_ingest"})
def embed_and_store(
    chunks: list[dict],
    collection_name: str,
    persist_directory: str,
) -> int:
    """Embed chunks with text-embedding-3-small and upsert into ChromaDB.

    Chunk IDs are deterministic ({collection_name}_{chunk_index}) so
    re-running ingest upserts rather than creating duplicates.

    Args:
        chunks: Output of chunk_document — list of text/metadata dicts.
        collection_name: Name of the ChromaDB collection to write to.
        persist_directory: Path where ChromaDB persists data to disk.

    Returns:
        Number of chunks stored.

    Raises:
        RuntimeError: If the OpenAI embedding call fails.
    """
    embeddings = OpenAIEmbeddings(model=EMBEDDING_MODEL)
    texts = [c["text"] for c in chunks]
    metadatas = [{"source": c["source"], "chunk_index": c["chunk_index"]} for c in chunks]
    ids = [f"{collection_name}_{c['chunk_index']}" for c in chunks]

    try:
        Chroma.from_texts(
            texts=texts,
            embedding=embeddings,
            metadatas=metadatas,
            ids=ids,
            collection_name=collection_name,
            persist_directory=persist_directory,
            collection_metadata={"hnsw:space": "cosine"},
        )
    except Exception as exc:
        raise RuntimeError(
            f"Failed to embed and store collection '{collection_name}': {exc}"
        ) from exc

    return len(chunks)


def ingest_all() -> None:
    """Orchestrate ingestion for all three knowledge base collections.

    Reads each .md file, chunks it, embeds the chunks, and stores them in
    their respective ChromaDB collection. Prints a status line per collection.
    """
    persist_directory = os.environ.get("CHROMA_PERSIST_DIRECTORY", "./chroma_db")
    project_root = Path(__file__).resolve().parents[2]

    print(f"Persisting ChromaDB to: {persist_directory}\n")

    for collection_name, relative_path in COLLECTIONS.items():
        path = project_root / relative_path
        print(f"[{collection_name}] Loading {path.name} ...", end=" ", flush=True)

        text = load_document(path)
        chunks = chunk_document(text, source=collection_name)
        count = embed_and_store(chunks, collection_name, persist_directory)

        print(f"{count} chunks ingested.")

    print("\nIngestion complete.")


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()
    ingest_all()
