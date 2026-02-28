"""Shared test fixtures."""

from __future__ import annotations

import json
import sqlite3
from unittest.mock import AsyncMock

import pytest


@pytest.fixture
def mock_llm():
    """Mock LLM that returns configurable responses."""
    llm = AsyncMock()
    llm.ainvoke = AsyncMock()
    return llm


@pytest.fixture
def tmp_db(tmp_path):
    """Create a temporary SQLite database with test data."""
    db_path = tmp_path / "test.db"
    conn = sqlite3.connect(str(db_path))
    conn.executescript("""
        CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT, price REAL);
        INSERT INTO products VALUES (1, 'Widget', 9.99);
        INSERT INTO products VALUES (2, 'Gadget', 19.99);
        INSERT INTO products VALUES (3, 'Doohickey', 29.99);
    """)
    conn.commit()
    conn.close()

    # Create schema registry
    registry = {
        "test": {
            "path": str(db_path),
            "tables": {
                "products": [
                    {"name": "id", "type": "INTEGER", "notnull": False, "pk": True},
                    {"name": "name", "type": "TEXT", "notnull": False, "pk": False},
                    {"name": "price", "type": "REAL", "notnull": False, "pk": False},
                ]
            },
        }
    }
    registry_path = tmp_path / "schema_registry.json"
    with open(registry_path, "w") as f:
        json.dump(registry, f)

    return tmp_path, registry_path
