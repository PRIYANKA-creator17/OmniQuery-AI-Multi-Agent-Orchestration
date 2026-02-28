"""Build FAISS vector index and schema registry from bootstrapped data."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

PROCESSED_DIR = Path(__file__).resolve().parents[1] / "processed"
RAW_DIR = Path(__file__).resolve().parents[1] / "raw"


def _load_documents() -> list[dict]:
    """Load all document corpora into a unified list."""
    docs = []

    # Synthetic enterprise docs
    synth_path = RAW_DIR / "synthetic_docs" / "corpus.jsonl"
    if synth_path.exists():
        with open(synth_path) as f:
            for line in f:
                doc = json.loads(line)
                doc["source"] = "synthetic_enterprise"
                docs.append(doc)
        print(f"  Loaded {len(docs)} synthetic enterprise docs")

    # BEIR corpora
    beir_dir = RAW_DIR / "beir"
    if beir_dir.exists():
        for subset_dir in beir_dir.iterdir():
            if not subset_dir.is_dir():
                continue
            corpus_path = subset_dir / "corpus.jsonl"
            if corpus_path.exists():
                count = 0
                with open(corpus_path, encoding="utf-8") as f:
                    for line in f:
                        doc = json.loads(line)
                        doc["source"] = f"beir_{subset_dir.name}"
                        docs.append(doc)
                        count += 1
                print(f"  Loaded {count} docs from BEIR/{subset_dir.name}")

    return docs


def _build_faiss_index(docs: list[dict]) -> None:
    """Build and save FAISS index from documents."""
    from langchain_community.vectorstores import FAISS
    from langchain_core.documents import Document
    from langchain_huggingface import HuggingFaceEmbeddings
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    print("  Loading embedding model (all-MiniLM-L6-v2)...")
    embeddings = HuggingFaceEmbeddings(
        model_name="all-MiniLM-L6-v2",
        model_kwargs={"device": "cpu"},
        encode_kwargs={"normalize_embeddings": True},
    )

    # Convert to LangChain documents
    lc_docs = []
    for doc in docs:
        text = doc.get("title", "") + "\n\n" + doc.get("text", "")
        metadata = {
            "id": doc.get("id", ""),
            "title": doc.get("title", ""),
            "source": doc.get("source", "unknown"),
            "category": doc.get("category", ""),
        }
        lc_docs.append(Document(page_content=text.strip(), metadata=metadata))

    # Chunk documents
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=512, chunk_overlap=64, length_function=len
    )
    chunks = splitter.split_documents(lc_docs)
    print(f"  Split {len(lc_docs)} docs into {len(chunks)} chunks")

    # Build FAISS index
    print("  Building FAISS index (this may take a few minutes on CPU)...")
    index_path = PROCESSED_DIR / "faiss_index"
    index_path.mkdir(parents=True, exist_ok=True)

    vectorstore = FAISS.from_documents(chunks, embeddings)
    vectorstore.save_local(str(index_path))
    print(f"  FAISS index saved to {index_path}")


def _build_schema_registry() -> None:
    """Scan all SQLite databases and build a schema registry."""
    registry = {}

    for db_file in PROCESSED_DIR.glob("*.db"):
        db_name = db_file.stem
        conn = sqlite3.connect(str(db_file))
        try:
            tables = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()

            db_schema = {}
            for (table_name,) in tables:
                cols = conn.execute(f"PRAGMA table_info([{table_name}])").fetchall()
                db_schema[table_name] = [
                    {"name": col[1], "type": col[2], "notnull": bool(col[3]), "pk": bool(col[5])}
                    for col in cols
                ]

            # Store relative path (from project root) for portability across machines
            relative_path = f"data/processed/{db_file.name}"
            registry[db_name] = {
                "path": relative_path,
                "tables": db_schema,
            }
            table_list = ", ".join(db_schema.keys())
            print(f"  Registered {db_name}: {table_list}")
        finally:
            conn.close()

    registry_path = PROCESSED_DIR / "schema_registry.json"
    with open(registry_path, "w") as f:
        json.dump(registry, f, indent=2)
    print(f"  Schema registry saved to {registry_path}")


def main() -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    print("=== Building Schema Registry ===")
    _build_schema_registry()

    print("\n=== Loading Document Corpora ===")
    docs = _load_documents()

    if docs:
        print(f"\n=== Building FAISS Index ({len(docs)} docs) ===")
        _build_faiss_index(docs)
    else:
        print("\nNo documents found — skipping FAISS index build.")
        print("Run generate_docs.py and/or download_beir.py first.")


if __name__ == "__main__":
    main()
