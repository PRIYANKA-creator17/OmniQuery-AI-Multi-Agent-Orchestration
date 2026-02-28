"""Text-to-SQL tool: generates SQL from natural language and executes it."""

from __future__ import annotations

import re
from typing import Any

import sqlparse

from omniquery.stores.sql_store import SQLStore
from omniquery.tools.base import ToolResult
from omniquery.utils.logging import get_logger

log = get_logger(__name__)

SQL_GENERATION_PROMPT = """Generate ONE SQLite query for this question.

Schema:
{schema}

Question: {query}

CRITICAL SQLite rules:
- Output exactly ONE query in ```sql ``` fences. No explanations.
- SQLite has NO YEAR(), MONTH(), DATE_PART(), EXTRACT(), ILIKE, TOP, DATEADD, DATEDIFF, GETDATE.
- For dates: use SUBSTR(column, 1, 4) for year, SUBSTR(column, 6, 2) for month, or column LIKE '2024%'
- For case-insensitive: use LOWER(column) LIKE lower_pattern
- Always alias computed columns (e.g. COUNT(*) AS total)
- Include LIMIT 100 unless the question asks for a specific count
- Only SELECT statements. No INSERT/UPDATE/DELETE/DROP.

```sql
"""


class SQLTool:
    """Generates and executes SQL queries against SQLite databases."""

    name = "sql_query"
    description = "Generates and executes SQL queries against relational databases"

    def __init__(self, sql_store: SQLStore, llm: Any) -> None:
        self._store = sql_store
        self._llm = llm

    async def execute(self, query: str, context: dict[str, Any] | None = None) -> ToolResult:
        # 1. Select database
        db_name = self._store.select_database(query)
        if db_name is None:
            return ToolResult(
                success=False,
                data=None,
                evidence="No matching database found for this query.",
                error="no_matching_database",
            )

        # 2. Get schema
        schema = self._store.get_schema_text(db_name)

        # 3. Generate SQL via LLM
        prompt = SQL_GENERATION_PROMPT.format(schema=schema, query=query)
        try:
            response = await self._llm.ainvoke(prompt)
            sql = self._extract_sql(response.content)
        except Exception as e:
            log.error("sql_generation_failed", error=str(e))
            return ToolResult(
                success=False,
                data=None,
                evidence=f"Failed to generate SQL: {e}",
                error="llm_error",
            )

        if not sql:
            return ToolResult(
                success=False,
                data=None,
                evidence="Could not extract a valid SQL query from LLM response.",
                error="parse_error",
            )

        # 3b. Rewrite MySQL/Postgres functions to SQLite equivalents
        sql = self._rewrite_to_sqlite(sql)

        # 4. Validate SQL safety
        if not self._is_safe_sql(sql):
            return ToolResult(
                success=False,
                data=None,
                evidence="Generated SQL contains unsafe operations (DML/DDL).",
                error="unsafe_sql",
            )

        # 5. Execute
        try:
            rows = self._store.execute_query(db_name, sql)
        except Exception as e:
            log.error("sql_execution_failed", sql=sql, error=str(e))
            return ToolResult(
                success=False,
                data=None,
                evidence=f"SQL execution failed: {e}\nGenerated SQL: {sql}",
                error="execution_error",
                metadata={"sql": sql, "db": db_name},
            )

        # 6. Format evidence
        evidence = self._format_evidence(sql, rows, db_name)

        return ToolResult(
            success=True,
            data=rows,
            evidence=evidence,
            metadata={"sql": sql, "db": db_name, "row_count": len(rows)},
        )

    @staticmethod
    def _extract_sql(text: str) -> str | None:
        """Extract a single SQL statement from LLM output."""
        sql = None

        # Try code fence extraction first (highest confidence)
        match = re.search(r"```sql\s*(.*?)\s*```", text, re.DOTALL | re.IGNORECASE)
        if match:
            sql = match.group(1).strip()
        else:
            # Try bare SELECT (most common case) — anchor to SELECT keyword
            match = re.search(r"(SELECT\s+.+?)(?:;|\Z)", text, re.DOTALL | re.IGNORECASE)
            if match:
                sql = match.group(1).strip()
            else:
                # Try CTE: WITH <name> AS ( ... )
                match = re.search(
                    r"(WITH\s+\w+\s+AS\s*\(.+?)(?:;|\Z)", text, re.DOTALL | re.IGNORECASE
                )
                if match:
                    sql = match.group(1).strip()

        if not sql:
            return None

        # Take only the FIRST valid statement if LLM output multiple
        statements = sqlparse.parse(sql)
        for stmt in statements:
            stripped = str(stmt).strip()
            if not stripped:
                continue
            upper = stripped.upper().lstrip()
            if upper.startswith("SELECT") or (upper.startswith("WITH") and " AS" in upper[:50]):
                # Remove trailing code fence artifacts
                stripped = re.sub(r"```.*$", "", stripped, flags=re.DOTALL).strip()
                stripped = stripped.rstrip(";").strip()
                return stripped

        return sql.rstrip(";").strip()

    @staticmethod
    def _rewrite_to_sqlite(sql: str) -> str:
        """Rewrite MySQL/Postgres functions to SQLite equivalents.

        Small LLMs often ignore prompt instructions and emit MySQL syntax.
        This catches the most common offenders programmatically.
        """
        original = sql

        # YEAR(col) -> CAST(SUBSTR(col, 1, 4) AS INTEGER)
        sql = re.sub(
            r"YEAR\s*\(\s*(\w+)\s*\)",
            r"CAST(SUBSTR(\1, 1, 4) AS INTEGER)",
            sql,
            flags=re.IGNORECASE,
        )

        # MONTH(col) -> CAST(SUBSTR(col, 6, 2) AS INTEGER)
        sql = re.sub(
            r"MONTH\s*\(\s*(\w+)\s*\)",
            r"CAST(SUBSTR(\1, 6, 2) AS INTEGER)",
            sql,
            flags=re.IGNORECASE,
        )

        # DATE_PART('year', col) or EXTRACT(YEAR FROM col)
        sql = re.sub(
            r"DATE_PART\s*\(\s*'year'\s*,\s*(\w+)\s*\)",
            r"CAST(SUBSTR(\1, 1, 4) AS INTEGER)",
            sql,
            flags=re.IGNORECASE,
        )
        sql = re.sub(
            r"EXTRACT\s*\(\s*YEAR\s+FROM\s+(\w+)\s*\)",
            r"CAST(SUBSTR(\1, 1, 4) AS INTEGER)",
            sql,
            flags=re.IGNORECASE,
        )
        sql = re.sub(
            r"EXTRACT\s*\(\s*MONTH\s+FROM\s+(\w+)\s*\)",
            r"CAST(SUBSTR(\1, 6, 2) AS INTEGER)",
            sql,
            flags=re.IGNORECASE,
        )

        # GETDATE() -> DATE('now')  (must come BEFORE DATEADD so nested calls resolve)
        sql = re.sub(r"\bGETDATE\s*\(\s*\)", "DATE('now')", sql, flags=re.IGNORECASE)

        # DATEADD(unit, N, expr) -> DATE(expr, 'N unit')
        # Uses a non-greedy match for the third arg to handle function calls like DATE('now')
        def _rewrite_dateadd(m: re.Match) -> str:
            unit = m.group(1).strip().lower()
            offset = m.group(2).strip()
            expr = m.group(3).strip()
            # Normalize unit to plural
            unit_plural = unit if unit.endswith("s") else unit + "s"
            sign = "+" if not offset.startswith("-") else ""
            return f"DATE({expr}, '{sign}{offset} {unit_plural}')"

        sql = re.sub(
            r"DATEADD\s*\(\s*(\w+)\s*,\s*(-?\d+)\s*,\s*([^)]+)\s*\)",
            _rewrite_dateadd,
            sql,
            flags=re.IGNORECASE,
        )

        # DATEDIFF(unit, expr1, expr2) -> CAST(JULIANDAY(expr2) - JULIANDAY(expr1) AS INTEGER)
        def _rewrite_datediff(m: re.Match) -> str:
            expr1 = m.group(2).strip()
            expr2 = m.group(3).strip()
            return f"CAST(JULIANDAY({expr2}) - JULIANDAY({expr1}) AS INTEGER)"

        sql = re.sub(
            r"DATEDIFF\s*\(\s*(\w+)\s*,\s*([^,]+)\s*,\s*([^)]+)\s*\)",
            _rewrite_datediff,
            sql,
            flags=re.IGNORECASE,
        )

        # ILIKE -> LIKE (SQLite LIKE is case-insensitive for ASCII by default)
        sql = re.sub(r"\bILIKE\b", "LIKE", sql, flags=re.IGNORECASE)

        # NOW() -> DATE('now')
        sql = re.sub(r"\bNOW\s*\(\s*\)", "DATE('now')", sql, flags=re.IGNORECASE)

        # CURDATE() -> DATE('now')
        sql = re.sub(r"\bCURDATE\s*\(\s*\)", "DATE('now')", sql, flags=re.IGNORECASE)

        if sql != original:
            log.info("sql_rewritten", original=original[:100], rewritten=sql[:100])

        return sql

    @staticmethod
    def _is_safe_sql(sql: str) -> bool:
        """Reject DML/DDL statements. Validates EACH statement individually.

        Catches semicolon-separated injection like "SELECT 1; DROP TABLE x"
        by rejecting any input with multiple non-empty statements.
        """
        dangerous = {"INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "TRUNCATE", "REPLACE"}
        parsed = sqlparse.parse(sql)

        if not parsed:
            return False

        non_empty = [s for s in parsed if str(s).strip()]

        # Reject multi-statement inputs (e.g. "SELECT 1; DROP TABLE x")
        if len(non_empty) > 1:
            return False

        for stmt in non_empty:
            stripped = str(stmt).strip()

            # Check sqlparse type classification
            stmt_type = stmt.get_type()
            if stmt_type and stmt_type.upper() not in ("SELECT", "UNKNOWN"):
                return False

            # Check leading keyword (catches edge cases sqlparse misses)
            first_token = stripped.split()[0].upper().rstrip("(") if stripped.split() else ""
            if first_token in dangerous:
                return False

        return True

    @staticmethod
    def _format_evidence(sql: str, rows: list[dict], db_name: str) -> str:
        """Format query results as human-readable evidence."""
        lines = [f"SQL Query (database: {db_name}):", f"  {sql}", ""]
        if not rows:
            lines.append("Result: No rows returned.")
        else:
            lines.append(f"Result ({len(rows)} rows):")
            # Table header
            headers = list(rows[0].keys())
            lines.append("  | " + " | ".join(headers) + " |")
            lines.append("  | " + " | ".join("---" for _ in headers) + " |")
            for row in rows[:20]:  # Cap display at 20 rows
                vals = [str(row.get(h, "")) for h in headers]
                lines.append("  | " + " | ".join(vals) + " |")
            if len(rows) > 20:
                lines.append(f"  ... ({len(rows) - 20} more rows)")
        return "\n".join(lines)
