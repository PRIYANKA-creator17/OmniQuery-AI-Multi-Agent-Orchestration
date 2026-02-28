"""Single-command data bootstrap — idempotent.

Checks which data artifacts already exist and only generates missing ones.
Run: python -m scripts.bootstrap
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"


def _run(module: str, description: str) -> None:
    print(f"  -> {description}...")
    result = subprocess.run(
        [sys.executable, "-m", module],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print(f"     FAILED: {result.stderr[:500]}")
        sys.exit(1)
    print(f"     Done.")


def main() -> None:
    print("=== OmniQuery-AI Bootstrap ===\n")

    db_path = PROCESSED_DIR / "ecommerce.db"
    docs_dir = PROCESSED_DIR / "documents"
    index_dir = PROCESSED_DIR / "faiss_index"

    if db_path.exists():
        print(f"[skip] Ecommerce DB already exists: {db_path}")
    else:
        _run("data.bootstrap.generate_ecommerce", "Generating ecommerce database")

    if docs_dir.exists() and any(docs_dir.iterdir()):
        print(f"[skip] Documents already exist: {docs_dir}")
    else:
        _run("data.bootstrap.generate_docs", "Generating enterprise documents")

    if index_dir.exists() and (index_dir / "index.faiss").exists():
        print(f"[skip] FAISS index already exists: {index_dir}")
    else:
        _run("data.bootstrap.build_indices", "Building FAISS index")

    print("\n=== Bootstrap complete ===")


if __name__ == "__main__":
    main()
