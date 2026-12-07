"""SQLite storage + matching. No Discord code here, so it can be tested on its own."""
import sqlite3
import time
from dataclasses import dataclass

SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    jump_url TEXT NOT NULL DEFAULT '',
    created REAL NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS items (
    listing_id INTEGER NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('offer', 'want')),
    item TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS items_lookup ON items(kind, item);
"""


@dataclass
class Match:
    listing_id: int
    user_id: int
    jump_url: str
    they_give: list[str]   # items the other user offers that the new poster wants
    they_want: list[str]   # items the other user wants that the new poster offers

    @property
    def perfect(self) -> bool:
        return bool(self.they_give and self.they_want)


class Store:
    def __init__(self, path: str = "data/trades.sqlite", max_age_days: int = 14):
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(SCHEMA)
        self.max_age = max_age_days * 86400

    def add(self, guild_id: int, user_id: int, offers: list[str], wants: list[str], jump_url: str = "", now: float | None = None) -> int:
        cur = self.db.execute("INSERT INTO listings (guild_id, user_id, jump_url, created) VALUES (?, ?, ?, ?)",
                              (guild_id, user_id, jump_url, time.time() if now is None else now))
        lid = cur.lastrowid
        self.db.executemany("INSERT INTO items VALUES (?, ?, ?)",
                            [(lid, "offer", i) for i in offers] + [(lid, "want", i) for i in wants])
        self.db.commit()
        return lid

    def find_matches(self, listing_id: int, now: float | None = None, max_age_days: int | None = None) -> list[Match]:
        """Other users' active listings in the same server that fit this one."""
        row = self.db.execute("SELECT guild_id, user_id FROM listings WHERE id = ?", (listing_id,)).fetchone()
        if not row:
            return []
        guild_id, user_id = row
        age = self.max_age if max_age_days is None else max_age_days * 86400
        since = (time.time() if now is None else now) - age
        mine = {k: [r[0] for r in self.db.execute("SELECT item FROM items WHERE listing_id = ? AND kind = ?", (listing_id, k))]
                for k in ("offer", "want")}
        found: dict[int, Match] = {}

        def collect(their_kind: str, my_items: list[str], field: str):
            if not my_items:
                return
            marks = ",".join("?" * len(my_items))
            q = (f"SELECT l.id, l.user_id, l.jump_url, i.item FROM items i JOIN listings l ON l.id = i.listing_id "
                 f"WHERE i.kind = ? AND i.item IN ({marks}) AND l.guild_id = ? AND l.user_id != ? AND l.active = 1 AND l.created >= ?")
            for lid, uid, url, item in self.db.execute(q, (their_kind, *my_items, guild_id, user_id, since)):
                m = found.setdefault(lid, Match(lid, uid, url, [], []))
                getattr(m, field).append(item)

        collect("offer", mine["want"], "they_give")   # they offer what I want
        collect("want", mine["offer"], "they_want")   # they want what I offer
        # perfect matches first, then the newest
        return sorted(found.values(), key=lambda m: (not m.perfect, -m.listing_id))

    def user_listings(self, guild_id: int, user_id: int) -> list[tuple[int, list[str], list[str]]]:
        out = []
        for (lid,) in self.db.execute("SELECT id FROM listings WHERE guild_id = ? AND user_id = ? AND active = 1 ORDER BY id DESC",
                                      (guild_id, user_id)):
            items = self.db.execute("SELECT kind, item FROM items WHERE listing_id = ?", (lid,)).fetchall()
            out.append((lid, [i for k, i in items if k == "offer"], [i for k, i in items if k == "want"]))
        return out

    def counts(self, guild_id: int) -> tuple[int, int]:
        """(open listings, all listings) of one server – shown on the dashboard."""
        row = self.db.execute("SELECT SUM(active), COUNT(*) FROM listings WHERE guild_id = ?", (guild_id,)).fetchone()
        return int(row[0] or 0), int(row[1] or 0)

    def close(self, listing_id: int, user_id: int) -> bool:
        cur = self.db.execute("UPDATE listings SET active = 0 WHERE id = ? AND user_id = ? AND active = 1", (listing_id, user_id))
        self.db.commit()
        return cur.rowcount == 1

    def expire_old(self, now: float | None = None) -> int:
        cur = self.db.execute("UPDATE listings SET active = 0 WHERE active = 1 AND created < ?", ((time.time() if now is None else now) - self.max_age,))
        self.db.commit()
        return cur.rowcount
