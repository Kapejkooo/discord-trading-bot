"""Per-server settings (what the dashboard edits). Plain SQLite, no Discord code."""
import json
import sqlite3

DEFAULTS = {
    "verify": True,            # verification button
    "roles": True,             # role picker
    "market": True,            # price lists, trade log, leaderboard, export
    "matcher": True,           # O:/F: trade matching
    "verified_role": "Verified",
    "pick_roles": ["EU", "NA", "Asia", "Buyer", "Seller"],
    "trade_channels": [],      # channel ids where O:/F: posts are read without pinging the bot
    "max_age_days": 14,
    "welcome_text": "Read the rules, then press the button to unlock the server.",
}
FEATURES = ("verify", "roles", "market", "matcher")


class Settings:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.conn.execute("CREATE TABLE IF NOT EXISTS guild_settings (guild_id INTEGER PRIMARY KEY, data TEXT NOT NULL)")
        self.conn.commit()

    def get(self, guild_id: int) -> dict:
        row = self.conn.execute("SELECT data FROM guild_settings WHERE guild_id = ?", (guild_id,)).fetchone()
        out = json.loads(json.dumps(DEFAULTS))
        if row:
            out.update({k: v for k, v in json.loads(row[0]).items() if k in DEFAULTS})
        return out

    def save(self, guild_id: int, values: dict) -> dict:
        cur = self.get(guild_id)
        cur.update(clean(values))
        self.conn.execute("INSERT INTO guild_settings VALUES (?, ?) ON CONFLICT(guild_id) DO UPDATE SET data = excluded.data",
                          (guild_id, json.dumps(cur)))
        self.conn.commit()
        return cur


def clean(values: dict) -> dict:
    """Only known keys, right types, sane sizes – the dashboard input is never trusted."""
    out = {}
    for k in FEATURES:
        if k in values:
            out[k] = bool(values[k])
    if "verified_role" in values:
        out["verified_role"] = str(values["verified_role"]).strip()[:100] or DEFAULTS["verified_role"]
    if "pick_roles" in values:
        names = [str(r).strip()[:100] for r in values["pick_roles"] if str(r).strip()]
        out["pick_roles"] = list(dict.fromkeys(names))[:25]          # Discord dropdowns hold max 25
    if "trade_channels" in values:
        out["trade_channels"] = [int(c) for c in values["trade_channels"] if str(c).isdigit()][:50]
    if "max_age_days" in values:
        out["max_age_days"] = max(1, min(90, int(values["max_age_days"])))
    if "welcome_text" in values:
        out["welcome_text"] = str(values["welcome_text"]).strip()[:1000] or DEFAULTS["welcome_text"]
    return out
