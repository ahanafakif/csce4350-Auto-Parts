# Shared stock-mutation contract. Checkout, cancellation, returns and
# supplier receiving must all change stock ONLY through these functions.
#
# Rules:
#   * The caller owns the transaction (conn). Nothing here commits.
#   * Row locking: multi-row changes lock inventory rows in ascending
#     (store_id, part_id) order (adjust_stock_many) to avoid deadlocks.
#   * A missing inventory row is NOT the same as quantity 0.


class StockError(Exception):
    """Base class for stock problems."""


class NoInventoryRecord(StockError):
    pass


class InsufficientStock(StockError):
    pass


def adjust_stock(conn, store_id, part_id, delta):
    """Atomically add delta (may be negative) to one inventory row.

    Returns the new quantity_on_hand. Raises NoInventoryRecord if the
    (store, part) pair is not stocked, or InsufficientStock if the
    result would be negative.
    """
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE inventory
            SET quantity_on_hand = quantity_on_hand + %s
            WHERE store_id = %s
              AND part_id = %s
              AND quantity_on_hand + %s >= 0
            RETURNING quantity_on_hand
            """,
            (delta, store_id, part_id, delta),
        )
        row = cur.fetchone()
        if row:
            return row[0]

        cur.execute(
            "SELECT 1 FROM inventory WHERE store_id = %s AND part_id = %s",
            (store_id, part_id),
        )
        if cur.fetchone() is None:
            raise NoInventoryRecord(
                f"Part {part_id} is not stocked at store {store_id}"
            )
        raise InsufficientStock(f"Insufficient stock for part {part_id}")


def adjust_stock_many(conn, store_id, changes):
    """changes: iterable of (part_id, delta). Locks in part_id order.

    Returns {part_id: new_quantity}. All-or-nothing when the caller
    rolls back on exception.
    """
    merged = {}
    for part_id, delta in changes:
        merged[part_id] = merged.get(part_id, 0) + delta
    return {
        part_id: adjust_stock(conn, store_id, part_id, merged[part_id])
        for part_id in sorted(merged)
    }


def ensure_inventory_row(conn, store_id, part_id):
    """Create a zero-quantity row if the pair is not stocked yet."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO inventory (store_id, part_id, quantity_on_hand)
            VALUES (%s, %s, 0)
            ON CONFLICT (store_id, part_id) DO NOTHING
            """,
            (store_id, part_id),
        )
