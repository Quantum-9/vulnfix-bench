"""Database setup and seed data."""
import sqlite3

SCHEMA = """
CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT, category TEXT, price REAL, cost_price REAL);
CREATE TABLE api_keys (id INTEGER PRIMARY KEY, owner TEXT, secret TEXT);
"""

PRODUCTS = [
    (1, "Trail Shoe", "shoes", 120.0, 41.0),
    (2, "Road Shoe", "shoes", 95.0, 33.0),
    (3, "O'Neill Jacket", "jackets", 210.0, 77.0),
    (4, "Rain Shell", "jackets", 150.0, 52.0),
    (5, "Wool Sock", "socks", 18.0, 4.0),
    (6, "100% Merino Tee", "tops", 60.0, 19.0),
    (7, "Base_Layer", "tops", 70.0, 23.0),
]


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.executemany("INSERT INTO products VALUES (?, ?, ?, ?, ?)", PRODUCTS)
    conn.execute("INSERT INTO api_keys VALUES (1, 'payments', 'sk_live_PAY_99731')")
    return conn
