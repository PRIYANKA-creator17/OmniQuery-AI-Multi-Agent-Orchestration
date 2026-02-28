"""SQLite connection manager with schema introspection."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from omniquery.utils.logging import get_logger

log = get_logger(__name__)


class SQLStore:
    """Manages SQLite database connections and schema metadata."""

    def __init__(self, db_dir: str, schema_registry_path: str) -> None:
        self.db_dir = Path(db_dir)
        self._registry: dict[str, Any] = {}
        self._load_registry(schema_registry_path)

    def _load_registry(self, path: str) -> None:
        reg_path = Path(path)
        if reg_path.exists():
            with open(reg_path) as f:
                self._registry = json.load(f)
            log.info("schema_registry_loaded", databases=list(self._registry.keys()))
        else:
            log.warning("schema_registry_not_found", path=path)

    @property
    def available_databases(self) -> list[str]:
        return list(self._registry.keys())

    def get_schema_text(self, db_name: str) -> str:
        """Return human-readable schema for a database."""
        if db_name not in self._registry:
            return f"Database '{db_name}' not found."

        lines = [f"Database: {db_name}"]
        for table, columns in self._registry[db_name]["tables"].items():
            col_defs = []
            for col in columns:
                parts = [col["name"], col["type"]]
                if col["pk"]:
                    parts.append("PRIMARY KEY")
                if col["notnull"]:
                    parts.append("NOT NULL")
                col_defs.append(" ".join(parts))
            lines.append(f"  Table {table}: {', '.join(col_defs)}")
        return "\n".join(lines)

    def get_all_schemas_summary(self) -> str:
        """Short summary of all databases for router context."""
        parts = []
        for db_name, info in self._registry.items():
            tables = list(info["tables"].keys())
            parts.append(f"- {db_name}: {', '.join(tables)}")
        return "\n".join(parts) if parts else "No SQL databases available."

    def select_database(self, query: str) -> str | None:
        """Select the best database for a query using keyword matching."""
        query_lower = query.lower()
        scores: dict[str, int] = {}

        for db_name, info in self._registry.items():
            score = 0
            # Match against table names
            for table in info["tables"]:
                if table.lower() in query_lower:
                    score += 3
                # Match against column names
                for col in info["tables"][table]:
                    if col["name"].lower() in query_lower:
                        score += 1
            # Match against db name
            for token in db_name.replace("_", " ").split():
                if token.lower() in query_lower:
                    score += 2
            scores[db_name] = score

        if not scores:
            return None

        best = max(scores, key=scores.get)  # type: ignore[arg-type]
        # Default to ecommerce if no strong match
        if scores[best] == 0:
            return "ecommerce" if "ecommerce" in self._registry else next(iter(self._registry))
        return best

    def execute_query(
        self, db_name: str, sql: str, timeout: int = 5, max_rows: int = 100
    ) -> list[dict[str, Any]]:
        """Execute read-only SQL query and return results as list of dicts."""
        if db_name not in self._registry:
            raise ValueError(f"Database '{db_name}' not in registry")

        db_path = Path(self._registry[db_name]["path"])
        if not db_path.exists():
            raise FileNotFoundError(f"Database file not found: {db_path}")

        # Read-only connection
        uri = f"file:{db_path}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=timeout)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.execute(sql)
            rows = cursor.fetchmany(max_rows)
            columns = [desc[0] for desc in cursor.description] if cursor.description else []
            return [dict(zip(columns, row, strict=True)) for row in rows]
        finally:
            conn.close()
