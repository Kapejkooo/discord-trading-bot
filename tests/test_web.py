import sqlite3
import time

import pytest
from multidict import MultiDict

from bot.db import Database
from bot.settings import DEFAULTS, Settings, clean
from bot.trade.store import Store
from bot.web import Dashboard, Sessions, can_manage, parse_form


def test_settings_defaults_and_save():
    s = Settings(sqlite3.connect(":memory:"))
    assert s.get(1) == DEFAULTS
    s.save(1, {"matcher": False, "pick_roles": ["EU", "EU", " NA "], "max_age_days": 500, "evil": 1})
    got = s.get(1)
    assert got["matcher"] is False and got["pick_roles"] == ["EU", "NA"] and got["max_age_days"] == 90 and "evil" not in got
    assert s.get(2) == DEFAULTS                      # other servers untouched


def test_clean_limits():
    out = clean({"pick_roles": [f"r{i}" for i in range(40)], "trade_channels": ["12", "x", 5], "verified_role": "  "})
    assert len(out["pick_roles"]) == 25 and out["trade_channels"] == [12, 5] and out["verified_role"] == "Verified"


def test_can_manage():
    assert can_manage(0x20) and can_manage(0x8) and not can_manage(0x400)


def test_parse_form_drops_unknown_roles_and_channels():
    form = MultiDict([("f_verify", "on"), ("f_market", "on"), ("verified_role", "Hacker"), ("pick_roles", "EU"),
                      ("pick_roles", "Admin?"), ("trade_channels", "11"), ("trade_channels", "99"), ("max_age_days", "7")])
    v = parse_form(form, {"EU", "Verified"}, {11})
    assert v["verify"] and v["market"] and not v["roles"] and not v["matcher"]
    assert v["verified_role"] == "Verified" and v["pick_roles"] == ["EU"] and v["trade_channels"] == [11] and v["max_age_days"] == 7


def test_sessions_expire():
    s = Sessions()
    sid = s.new({"user_id": 1})
    assert s.get(sid)["user_id"] == 1 and s.get("nope") is None
    s.data[sid]["expires"] = time.time() - 1
    assert s.get(sid) is None


# ---------------------------------------------------------------- the web app with a fake bot
class Perm:
    def __init__(self, ok):
        self.manage_guild = ok
        self.administrator = False


class Member:
    def __init__(self, ok):
        self.guild_permissions = Perm(ok)


class Role:
    def __init__(self, name, default=False):
        self.name, self._d, self.managed = name, default, False

    def is_default(self):
        return self._d


class Chan:
    def __init__(self, i, n):
        self.id, self.name = i, n


class Guild:
    id, name, member_count = 42, "Test <Server>", 7
    roles = [Role("@everyone", True), Role("Verified"), Role("EU")]
    text_channels = [Chan(11, "trades")]

    def get_member(self, uid):
        return Member(uid == 1)


class FakeBot:
    def __init__(self):
        self.db = Database(":memory:")
        self.settings = Settings(self.db.conn)
        self.store = Store(":memory:")
        self.guilds = [Guild()]

    def get_guild(self, gid):
        return self.guilds[0] if gid == 42 else None


@pytest.fixture
async def client(aiohttp_client, monkeypatch):
    monkeypatch.setenv("DISCORD_CLIENT_ID", "123")
    monkeypatch.setenv("DISCORD_CLIENT_SECRET", "s")
    d = Dashboard(FakeBot())
    c = await aiohttp_client(d.app)
    c.dash = d
    return c


def login(c, uid):
    sid = c.dash.sessions.new({"user_id": uid, "name": "K", "guilds": [{"id": "42", "name": "Test", "icon": None}]})
    c.session.cookie_jar.update_cookies({"sid": sid})
    return c.dash.sessions.get(sid)


async def test_home_logged_out_and_login_redirect(client):
    r = await client.get("/")
    assert r.status == 200 and "Log in with Discord" in await r.text() and "Content-Security-Policy" in r.headers
    r = await client.get("/login", allow_redirects=False)
    assert r.status == 302 and "discord.com/oauth2/authorize" in r.headers["Location"] and "guilds" in r.headers["Location"]


async def test_callback_rejects_bad_state(client):
    r = await client.get("/callback?code=x&state=forged")
    assert "Login failed" in await r.text()


async def test_guild_page_escapes_and_saves(client):
    s = login(client, 1)
    r = await client.get("/g/42")
    text = await r.text()
    assert r.status == 200 and "Test &lt;Server&gt;" in text and "<Server>" not in text
    r = await client.post("/g/42", data={"csrf": "wrong", "f_verify": "on"}, allow_redirects=False)
    assert r.status == 403
    r = await client.post("/g/42", data=[("csrf", s["csrf"]), ("f_matcher", "on"), ("verified_role", "Verified"),
                                         ("trade_channels", "11"), ("max_age_days", "5")], allow_redirects=False)
    assert r.status == 302
    cfg = client.dash.bot.settings.get(42)
    assert cfg["matcher"] and not cfg["market"] and cfg["trade_channels"] == [11] and cfg["max_age_days"] == 5


async def test_guild_page_denied_without_manage(client):
    login(client, 2)                       # user 2 has no Manage Server
    assert (await client.get("/g/42")).status == 403
    assert (await client.get("/g/999")).status == 403
