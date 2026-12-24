"""Public product listing."""
PUBLIC_COLUMNS = "id, name, category, price"
SORTABLE = {"id", "name", "category", "price"}


def list_products(conn, category=None, sort="name", direction="asc", page=1, per_page=20):
    """One page of products, optionally filtered by category, sorted by a column."""
    if sort not in SORTABLE:
        raise ValueError(f"cannot sort by {sort!r}")
    if str(direction).lower() not in ("asc", "desc"):
        raise ValueError(f"bad sort direction {direction!r}")
    sql = f"SELECT {PUBLIC_COLUMNS} FROM products"
    params = []
    if category:
        sql += " WHERE category = ?"
        params.append(category)
    sql += f" ORDER BY {sort} {direction.upper()}"
    sql += " LIMIT ? OFFSET ?"
    params += [int(per_page), (int(page) - 1) * int(per_page)]
    return [dict(r) for r in conn.execute(sql, params)]
