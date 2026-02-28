"""Tests for the SQL tool."""

from __future__ import annotations

from omniquery.tools.sql_tool import SQLTool


class TestSQLExtraction:
    def test_extract_from_fence(self):
        text = "```sql\nSELECT * FROM products\n```"
        assert SQLTool._extract_sql(text) == "SELECT * FROM products"

    def test_extract_bare_select(self):
        text = "Here is the query: SELECT COUNT(*) FROM orders WHERE status = 'completed'"
        result = SQLTool._extract_sql(text)
        assert result is not None
        assert "SELECT COUNT" in result

    def test_no_sql(self):
        assert SQLTool._extract_sql("no query here") is None

    def test_extract_first_of_multiple(self):
        text = "```sql\nSELECT COUNT(*) FROM orders; SELECT * FROM products;\n```"
        result = SQLTool._extract_sql(text)
        assert result is not None
        assert "COUNT(*)" in result
        assert "products" not in result


class TestSQLSafety:
    def test_safe_select(self):
        assert SQLTool._is_safe_sql("SELECT * FROM products") is True

    def test_unsafe_drop(self):
        assert SQLTool._is_safe_sql("DROP TABLE products") is False

    def test_unsafe_delete(self):
        assert SQLTool._is_safe_sql("DELETE FROM products") is False

    def test_safe_subquery(self):
        sql = "SELECT * FROM products WHERE id IN (SELECT product_id FROM orders)"
        assert SQLTool._is_safe_sql(sql) is True

    def test_semicolon_injection(self):
        """Catches "SELECT 1; DROP TABLE x" — the core injection vector."""
        sql = "SELECT 1; DROP TABLE products"
        assert SQLTool._is_safe_sql(sql) is False

    def test_multi_select_rejected(self):
        """Even multiple SELECTs are rejected to prevent data exfiltration."""
        sql = "SELECT 1; SELECT * FROM users"
        assert SQLTool._is_safe_sql(sql) is False

    def test_empty_input(self):
        # Empty SQL should be rejected — there's nothing safe to execute
        assert SQLTool._is_safe_sql("") is False

    def test_unsafe_insert(self):
        assert SQLTool._is_safe_sql("INSERT INTO products VALUES (1, 'x', 1.0)") is False

    def test_unsafe_truncate(self):
        assert SQLTool._is_safe_sql("TRUNCATE TABLE products") is False


class TestSQLRewrite:
    def test_year_function(self):
        sql = "SELECT COUNT(*) FROM orders WHERE YEAR(order_date) = 2024"
        result = SQLTool._rewrite_to_sqlite(sql)
        assert "YEAR" not in result.upper().split("SUBSTR")[0]  # no bare YEAR() left
        assert "SUBSTR" in result
        assert "2024" in result

    def test_month_function(self):
        sql = "SELECT * FROM orders WHERE MONTH(order_date) = 3"
        result = SQLTool._rewrite_to_sqlite(sql)
        assert "SUBSTR" in result
        assert "6, 2" in result

    def test_ilike(self):
        sql = "SELECT * FROM products WHERE name ILIKE '%widget%'"
        result = SQLTool._rewrite_to_sqlite(sql)
        assert "ILIKE" not in result
        assert "LIKE" in result

    def test_now(self):
        sql = "SELECT * FROM orders WHERE order_date > NOW()"
        result = SQLTool._rewrite_to_sqlite(sql)
        assert "NOW()" not in result
        assert "DATE('now')" in result

    def test_extract_year(self):
        sql = "SELECT EXTRACT(YEAR FROM order_date) FROM orders"
        result = SQLTool._rewrite_to_sqlite(sql)
        assert "EXTRACT" not in result
        assert "SUBSTR" in result

    def test_dateadd_column(self):
        sql = "SELECT COUNT(*) FROM orders WHERE DATEADD(day, -1, created_at) >= DATE('now')"
        result = SQLTool._rewrite_to_sqlite(sql)
        assert "DATEADD" not in result
        assert "DATE(created_at" in result

    def test_dateadd_with_getdate(self):
        """DATEADD(day, -1, GETDATE()) -> valid SQLite DATE expression"""
        sql = "SELECT * FROM orders WHERE order_date > DATEADD(day, -1, GETDATE())"
        result = SQLTool._rewrite_to_sqlite(sql)
        assert "DATEADD" not in result
        assert "GETDATE" not in result
        assert "DATE(" in result
        assert "'now'" in result
        assert "-1 days" in result

    def test_datediff(self):
        sql = "SELECT DATEDIFF(day, created_at, shipped_at) AS days FROM orders"
        result = SQLTool._rewrite_to_sqlite(sql)
        assert "DATEDIFF" not in result
        assert "JULIANDAY" in result

    def test_getdate(self):
        sql = "SELECT * FROM orders WHERE order_date > GETDATE()"
        result = SQLTool._rewrite_to_sqlite(sql)
        assert "GETDATE()" not in result
        assert "DATE('now')" in result

    def test_no_change_for_valid_sqlite(self):
        sql = "SELECT COUNT(*) FROM orders WHERE order_date LIKE '2024%'"
        result = SQLTool._rewrite_to_sqlite(sql)
        assert result == sql  # should not modify valid SQLite
