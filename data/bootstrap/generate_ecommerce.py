"""Generate synthetic ecommerce SQLite database + gold SQL evaluation set."""

from __future__ import annotations

import json
import random
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

PROCESSED_DIR = Path(__file__).resolve().parents[1] / "processed"
EVAL_DIR = Path(__file__).resolve().parents[1] / "eval"

NUM_CATEGORIES = 20
NUM_PRODUCTS = 500
NUM_CUSTOMERS = 10_000
NUM_ORDERS = 50_000
NUM_REVIEWS = 20_000


def _create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            description TEXT
        );
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            category_id INTEGER REFERENCES categories(id),
            price REAL NOT NULL,
            stock INTEGER DEFAULT 0,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY,
            first_name TEXT NOT NULL,
            last_name TEXT NOT NULL,
            email TEXT UNIQUE,
            city TEXT,
            country TEXT,
            joined_at TEXT
        );
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY,
            customer_id INTEGER REFERENCES customers(id),
            order_date TEXT NOT NULL,
            status TEXT DEFAULT 'completed',
            total REAL
        );
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY,
            order_id INTEGER REFERENCES orders(id),
            product_id INTEGER REFERENCES products(id),
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY,
            product_id INTEGER REFERENCES products(id),
            customer_id INTEGER REFERENCES customers(id),
            rating INTEGER CHECK(rating BETWEEN 1 AND 5),
            review_text TEXT,
            created_at TEXT
        );
    """)


def _populate(conn: sqlite3.Connection) -> None:
    from faker import Faker

    fake = Faker()
    random.seed(42)
    Faker.seed(42)

    # Categories
    cat_names = [
        "Electronics", "Clothing", "Home & Garden", "Sports", "Books",
        "Toys", "Beauty", "Automotive", "Food & Beverage", "Health",
        "Office Supplies", "Pet Supplies", "Jewelry", "Music", "Movies",
        "Software", "Outdoor", "Baby", "Tools", "Art Supplies",
    ]
    for i, name in enumerate(cat_names[:NUM_CATEGORIES], 1):
        conn.execute(
            "INSERT INTO categories VALUES (?, ?, ?)",
            (i, name, fake.sentence()),
        )

    # Products
    for i in range(1, NUM_PRODUCTS + 1):
        conn.execute(
            "INSERT INTO products VALUES (?, ?, ?, ?, ?, ?)",
            (
                i,
                fake.catch_phrase(),
                random.randint(1, NUM_CATEGORIES),
                round(random.uniform(5.0, 500.0), 2),
                random.randint(0, 1000),
                fake.date_between("-2y", "today").isoformat(),
            ),
        )

    # Customers
    for i in range(1, NUM_CUSTOMERS + 1):
        conn.execute(
            "INSERT INTO customers VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                i,
                fake.first_name(),
                fake.last_name(),
                f"user{i}@{fake.free_email_domain()}",
                fake.city(),
                fake.country_code(),
                fake.date_between("-3y", "today").isoformat(),
            ),
        )

    # Orders
    base_date = datetime(2023, 1, 1)
    statuses = ["completed", "completed", "completed", "shipped", "pending", "cancelled"]
    for i in range(1, NUM_ORDERS + 1):
        order_date = base_date + timedelta(days=random.randint(0, 730))
        conn.execute(
            "INSERT INTO orders VALUES (?, ?, ?, ?, ?)",
            (
                i,
                random.randint(1, NUM_CUSTOMERS),
                order_date.date().isoformat(),
                random.choice(statuses),
                0,  # updated below
            ),
        )

    # Order items
    item_id = 1
    for order_id in range(1, NUM_ORDERS + 1):
        num_items = random.randint(1, 5)
        total = 0.0
        for _ in range(num_items):
            product_id = random.randint(1, NUM_PRODUCTS)
            qty = random.randint(1, 3)
            row = conn.execute(
                "SELECT price FROM products WHERE id = ?", (product_id,)
            ).fetchone()
            price = row[0] if row else 10.0
            total += price * qty
            conn.execute(
                "INSERT INTO order_items VALUES (?, ?, ?, ?, ?)",
                (item_id, order_id, product_id, qty, price),
            )
            item_id += 1
        conn.execute(
            "UPDATE orders SET total = ? WHERE id = ?",
            (round(total, 2), order_id),
        )

    # Reviews
    for i in range(1, NUM_REVIEWS + 1):
        conn.execute(
            "INSERT INTO reviews VALUES (?, ?, ?, ?, ?, ?)",
            (
                i,
                random.randint(1, NUM_PRODUCTS),
                random.randint(1, NUM_CUSTOMERS),
                random.choices([1, 2, 3, 4, 5], weights=[5, 10, 20, 35, 30])[0],
                fake.paragraph(nb_sentences=2),
                fake.date_between("-1y", "today").isoformat(),
            ),
        )

    conn.commit()


def _generate_gold_sql() -> list[dict]:
    """Generate evaluation pairs: natural language question -> SQL -> expected route."""
    pairs = [
        {
            "query": "What are the top 5 products by total revenue?",
            "sql": "SELECT p.name, SUM(oi.quantity * oi.unit_price) AS revenue FROM order_items oi JOIN products p ON oi.product_id = p.id GROUP BY p.id ORDER BY revenue DESC LIMIT 5",
            "db": "ecommerce",
        },
        {
            "query": "How many orders were placed in 2024?",
            "sql": "SELECT COUNT(*) FROM orders WHERE order_date LIKE '2024%'",
            "db": "ecommerce",
        },
        {
            "query": "What is the average product rating by category?",
            "sql": "SELECT c.name, ROUND(AVG(r.rating), 2) AS avg_rating FROM reviews r JOIN products p ON r.product_id = p.id JOIN categories c ON p.category_id = c.id GROUP BY c.id ORDER BY avg_rating DESC",
            "db": "ecommerce",
        },
        {
            "query": "Which customers have placed more than 10 orders?",
            "sql": "SELECT c.first_name, c.last_name, COUNT(o.id) AS order_count FROM customers c JOIN orders o ON o.customer_id = c.id GROUP BY c.id HAVING order_count > 10 ORDER BY order_count DESC",
            "db": "ecommerce",
        },
        {
            "query": "What is the total revenue per month in 2024?",
            "sql": "SELECT SUBSTR(order_date, 1, 7) AS month, ROUND(SUM(total), 2) AS revenue FROM orders WHERE order_date LIKE '2024%' GROUP BY month ORDER BY month",
            "db": "ecommerce",
        },
        {
            "query": "How many products are in each category?",
            "sql": "SELECT c.name, COUNT(p.id) AS product_count FROM categories c LEFT JOIN products p ON p.category_id = c.id GROUP BY c.id ORDER BY product_count DESC",
            "db": "ecommerce",
        },
        {
            "query": "What is the average order value?",
            "sql": "SELECT ROUND(AVG(total), 2) AS avg_order_value FROM orders WHERE status = 'completed'",
            "db": "ecommerce",
        },
        {
            "query": "Which are the top 3 cities by number of customers?",
            "sql": "SELECT city, COUNT(*) AS num_customers FROM customers GROUP BY city ORDER BY num_customers DESC LIMIT 3",
            "db": "ecommerce",
        },
        {
            "query": "Show products with no reviews",
            "sql": "SELECT p.name, p.price FROM products p LEFT JOIN reviews r ON r.product_id = p.id WHERE r.id IS NULL",
            "db": "ecommerce",
        },
        {
            "query": "What percentage of orders are cancelled?",
            "sql": "SELECT ROUND(100.0 * SUM(CASE WHEN status = 'cancelled' THEN 1 ELSE 0 END) / COUNT(*), 2) AS cancel_pct FROM orders",
            "db": "ecommerce",
        },
        {
            "query": "List the 10 most expensive products",
            "sql": "SELECT name, price FROM products ORDER BY price DESC LIMIT 10",
            "db": "ecommerce",
        },
        {
            "query": "What is the total number of items sold per product?",
            "sql": "SELECT p.name, SUM(oi.quantity) AS total_sold FROM order_items oi JOIN products p ON oi.product_id = p.id GROUP BY p.id ORDER BY total_sold DESC LIMIT 20",
            "db": "ecommerce",
        },
    ]
    return pairs


def main() -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    EVAL_DIR.mkdir(parents=True, exist_ok=True)

    db_path = PROCESSED_DIR / "ecommerce.db"
    if db_path.exists():
        db_path.unlink()

    print(f"Creating ecommerce database at {db_path}")
    conn = sqlite3.connect(str(db_path))
    _create_schema(conn)
    _populate(conn)

    # Verify
    count = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    print(f"  Orders: {count}")
    count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    print(f"  Products: {count}")
    count = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
    print(f"  Customers: {count}")
    conn.close()

    # Gold eval set
    gold = _generate_gold_sql()
    gold_path = EVAL_DIR / "sql_gold.jsonl"
    with open(gold_path, "w") as f:
        for entry in gold:
            f.write(json.dumps(entry) + "\n")
    print(f"  SQL gold set: {len(gold)} examples -> {gold_path}")


if __name__ == "__main__":
    main()
