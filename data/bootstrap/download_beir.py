"""Download BEIR benchmark subsets for retrieval evaluation."""

from __future__ import annotations

import json
from pathlib import Path

RAW_DIR = Path(__file__).resolve().parents[1] / "raw" / "beir"

DATASETS = ["scifact"]  # Small, high-quality, good relevance judgments


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    try:
        from datasets import load_dataset
    except ImportError:
        print("Install datasets: pip install datasets")
        print("Skipping BEIR download — synthetic docs will still work.")
        return

    for name in DATASETS:
        print(f"Downloading BEIR/{name}...")
        out_dir = RAW_DIR / name
        out_dir.mkdir(exist_ok=True)

        try:
            # Load corpus
            corpus_ds = load_dataset(f"BeIR/{name}", "corpus", split="corpus")
            corpus_path = out_dir / "corpus.jsonl"
            with open(corpus_path, "w", encoding="utf-8") as f:
                for doc in corpus_ds:
                    record = {
                        "id": doc["_id"],
                        "title": doc.get("title", ""),
                        "text": doc.get("text", ""),
                    }
                    f.write(json.dumps(record) + "\n")
            print(f"  Corpus: {len(corpus_ds)} docs -> {corpus_path}")

            # Load queries
            queries_ds = load_dataset(f"BeIR/{name}", "queries", split="queries")
            queries_path = out_dir / "queries.jsonl"
            with open(queries_path, "w", encoding="utf-8") as f:
                for q in queries_ds:
                    record = {"id": q["_id"], "text": q["text"]}
                    f.write(json.dumps(record) + "\n")
            print(f"  Queries: {len(queries_ds)} -> {queries_path}")

        except Exception as e:
            print(f"  Error downloading {name}: {e}")
            print("  Skipping — synthetic docs provide vector retrieval capability.")
            continue

    print("BEIR bootstrap complete")


if __name__ == "__main__":
    main()
