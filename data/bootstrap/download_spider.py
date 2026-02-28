"""Download Spider dataset from HuggingFace and create SQLite databases."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

RAW_DIR = Path(__file__).resolve().parents[1] / "raw" / "spider"
PROCESSED_DIR = Path(__file__).resolve().parents[1] / "processed"
EVAL_DIR = Path(__file__).resolve().parents[1] / "eval"

# Subset of Spider domains — small, well-structured, good for demos
TARGET_DBS = [
    "concert_singer",
    "pets_1",
    "car_1",
    "employee_hire_evaluation",
    "student_transcripts_tracking",
]


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    EVAL_DIR.mkdir(parents=True, exist_ok=True)

    try:
        from datasets import load_dataset
    except ImportError:
        print("Install datasets: pip install datasets")
        print("Skipping Spider download — synthetic data will still work.")
        return

    print("Downloading Spider dataset from HuggingFace...")
    try:
        ds = load_dataset("xlangai/spider", split="train", trust_remote_code=True)
    except Exception as e:
        print(f"Could not download Spider dataset: {e}")
        print("Skipping — synthetic ecommerce data provides SQL capability.")
        return

    # Filter to target databases
    filtered = [ex for ex in ds if ex.get("db_id") in TARGET_DBS]
    print(f"  Filtered {len(filtered)} examples across {len(TARGET_DBS)} databases")

    # Save question/SQL pairs
    questions_path = RAW_DIR / "questions.jsonl"
    with open(questions_path, "w") as f:
        for ex in filtered:
            record = {
                "question": ex["question"],
                "sql": ex["query"],
                "db_id": ex["db_id"],
            }
            f.write(json.dumps(record) + "\n")
    print(f"  Saved {len(filtered)} Q&A pairs -> {questions_path}")

    # Create SQLite databases from Spider schemas
    # Spider's create_table field contains DDL
    created_dbs = set()
    for ex in filtered:
        db_id = ex["db_id"]
        if db_id in created_dbs:
            continue

        db_path = PROCESSED_DIR / f"spider_{db_id}.db"
        if db_path.exists():
            created_dbs.add(db_id)
            continue

        # Extract schema from the dataset
        create_sql = ex.get("create_table", "")
        if not create_sql:
            continue

        conn = sqlite3.connect(str(db_path))
        try:
            conn.executescript(create_sql)
            conn.commit()
            created_dbs.add(db_id)
            print(f"  Created {db_path.name}")
        except sqlite3.Error as e:
            print(f"  Schema error for {db_id}: {e}")
        finally:
            conn.close()

    print(f"Spider bootstrap complete: {len(created_dbs)} databases created")


if __name__ == "__main__":
    main()
