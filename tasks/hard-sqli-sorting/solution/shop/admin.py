"""Staff search across the catalogue."""
from .catalogue import PUBLIC_COLUMNS


def search(conn, term: str, limit: int = 10):
    """Products whose name contains `term`, case-insensitively."""
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    sql = f"SELECT {PUBLIC_COLUMNS} FROM products WHERE name LIKE ? ESCAPE '\\' ORDER BY id LIMIT ?"
    return [dict(r) for r in conn.execute(sql, (f"%{escaped}%", int(limit)))]
