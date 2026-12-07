"""SQLite storage for prices and the trade log. Every row belongs to one server (guild_id),
so servers never see each other's data. No Discord code in here, so it is easy to test."""
import sqlite3
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS prices (
    guild_id   INTEGER NOT NULL,
    region     TEXT NOT NULL,
    item       TEXT NOT NULL,
    price      REAL NOT NULL CHECK (price >= 0),
    updated_by INTEGER NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (guild_id, region, item)
);
CREATE TABLE IF NOT EXISTS trades (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id   INTEGER NOT NULL,
    user_id    INTEGER NOT NULL,
    region     TEXT NOT NULL,
    item       TEXT NOT NULL,
    quantity   INTEGER NOT NULL CHECK (quantity > 0),
    price      REAL NOT NULL CHECK (price >= 0),
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS trades_guild_user ON trades(guild_id, user_id);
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
        self._migrate_v1()
        self.conn.executescript(SCHEMA)

    def _migrate_v1(self):
        """Version 1 had no guild_id. Keep old rows under guild 0 instead of losing them."""
        cols = [r[1] for r in self.conn.execute("PRAGMA table_info(prices)")]
        if cols and "guild_id" not in cols:
            self.conn.executescript("ALTER TABLE prices RENAME TO prices_v1; ALTER TABLE trades RENAME TO trades_v1;")
            self.conn.executescript(SCHEMA)
            self.conn.executescript(
                "INSERT INTO prices SELECT 0, region, item, price, updated_by, updated_at FROM prices_v1;"
                "INSERT INTO trades SELECT id, 0, user_id, region, item, quantity, price, created_at FROM trades_v1;"
                "DROP TABLE prices_v1; DROP TABLE trades_v1;")
            self.conn.commit()

    # ---------------------------------------------------------- prices
    def set_price(self, guild_id: int, region: str, item: str, price: float, user_id: int) -> None:
        region, item = _clean(region, "region").lower(), _clean(item, "item").lower()
        if price < 0:
            raise ValueError("price cannot be negative")
        self.conn.execute(
            "INSERT INTO prices VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(guild_id, region, item) DO UPDATE SET price=excluded.price, "
            "updated_by=excluded.updated_by, updated_at=excluded.updated_at",
            (guild_id, region, item, round(price, 2), user_id, _now()))
        self.conn.commit()

    def prices(self, guild_id: int, region: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT item, price, updated_at FROM prices WHERE guild_id = ? AND region = ? ORDER BY item",
            (guild_id, region.strip().lower())).fetchall()

    def regions(self, guild_id: int) -> list[str]:
        return [r[0] for r in self.conn.execute(
            "SELECT DISTINCT region FROM prices WHERE guild_id = ? ORDER BY region", (guild_id,))]

    # ---------------------------------------------------------- trades
    def log_trade(self, guild_id: int, user_id: int, region: str, item: str, quantity: int, price: float) -> int:
        region, item = _clean(region, "region").lower(), _clean(item, "item").lower()
        if quantity <= 0:
            raise ValueError("quantity must be at least 1")
        if price < 0:
            raise ValueError("price cannot be negative")
        cur = self.conn.execute(
            "INSERT INTO trades (guild_id, user_id, region, item, quantity, price, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (guild_id, user_id, region, item, quantity, round(price, 2), _now()))
        self.conn.commit()
        return cur.lastrowid

    def leaderboard(self, guild_id: int, limit: int = 10) -> list[sqlite3.Row]:
        """Users ranked by total trade value (quantity x price)."""
        return self.conn.execute(
            "SELECT user_id, COUNT(*) AS trades, ROUND(SUM(quantity * price), 2) AS volume "
            "FROM trades WHERE guild_id = ? GROUP BY user_id ORDER BY volume DESC, trades DESC LIMIT ?",
            (guild_id, limit)).fetchall()

    def all_trades(self, guild_id: int) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT id, user_id, region, item, quantity, price, created_at FROM trades WHERE guild_id = ? ORDER BY id",
            (guild_id,)).fetchall()

    def stats(self, guild_id: int) -> dict:
        t = self.conn.execute("SELECT COUNT(*), COALESCE(ROUND(SUM(quantity * price), 2), 0) FROM trades WHERE guild_id = ?",
                              (guild_id,)).fetchone()
        p = self.conn.execute("SELECT COUNT(*) FROM prices WHERE guild_id = ?", (guild_id,)).fetchone()
        return {"trades": t[0], "volume": t[1], "prices": p[0]}

    def close(self) -> None:
        self.conn.close()
