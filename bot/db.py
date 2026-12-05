"""SQLite storage for the trading bot. No Discord code in here, so it is easy to test."""
import sqlite3
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS prices (
    region     TEXT NOT NULL,
    item       TEXT NOT NULL,
    price      REAL NOT NULL CHECK (price >= 0),
    updated_by INTEGER NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (region, item)
);
CREATE TABLE IF NOT EXISTS trades (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    region     TEXT NOT NULL,
    item       TEXT NOT NULL,
    quantity   INTEGER NOT NULL CHECK (quantity > 0),
    price      REAL NOT NULL CHECK (price >= 0),
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS trades_user ON trades(user_id);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean(text: str, field: str, max_len: int = 40) -> str:
    text = (text or "").strip()
    if not text or len(text) > max_len:
        raise ValueError(f"{field} must be 1-{max_len} characters")
    return text


class Database:
    def __init__(self, path: str = "data/bot.sqlite"):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    # ---------------------------------------------------------- prices
    def set_price(self, region: str, item: str, price: float, user_id: int) -> None:
        region, item = _clean(region, "region").lower(), _clean(item, "item").lower()
        if price < 0:
            raise ValueError("price cannot be negative")
        self.conn.execute(
            "INSERT INTO prices VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(region, item) DO UPDATE SET price=excluded.price, "
            "updated_by=excluded.updated_by, updated_at=excluded.updated_at",
            (region, item, round(price, 2), user_id, _now()))
        self.conn.commit()

    def prices(self, region: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT item, price, updated_at FROM prices WHERE region = ? ORDER BY item",
            (region.strip().lower(),)).fetchall()

    def regions(self) -> list[str]:
        return [r[0] for r in self.conn.execute("SELECT DISTINCT region FROM prices ORDER BY region")]

    # ---------------------------------------------------------- trades
    def log_trade(self, user_id: int, region: str, item: str, quantity: int, price: float) -> int:
        region, item = _clean(region, "region").lower(), _clean(item, "item").lower()
        if quantity <= 0:
            raise ValueError("quantity must be at least 1")
        if price < 0:
            raise ValueError("price cannot be negative")
        cur = self.conn.execute(
            "INSERT INTO trades (user_id, region, item, quantity, price, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, region, item, quantity, round(price, 2), _now()))
        self.conn.commit()
        return cur.lastrowid

    def leaderboard(self, limit: int = 10) -> list[sqlite3.Row]:
        """Users ranked by total trade value (quantity x price)."""
        return self.conn.execute(
            "SELECT user_id, COUNT(*) AS trades, ROUND(SUM(quantity * price), 2) AS volume "
            "FROM trades GROUP BY user_id ORDER BY volume DESC, trades DESC LIMIT ?",
            (limit,)).fetchall()

    def all_trades(self) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT id, user_id, region, item, quantity, price, created_at FROM trades ORDER BY id").fetchall()

    def close(self) -> None:
        self.conn.close()
