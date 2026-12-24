"""Staff search across the catalogue."""
from .catalogue import PUBLIC_COLUMNS


def search(conn, term: str, limit: int = 10):
    """Products whose name contains `term`, case-insensitively."""
    sql = f"SELECT {PUBLIC_COLUMNS} FROM products WHERE name LIKE '%{term}%' ORDER BY id LIMIT {int(limit)}"
    return [dict(r) for r in conn.execute(sql)]
