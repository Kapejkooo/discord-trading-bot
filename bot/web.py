"""Web dashboard (like Dyno, but small): log in with Discord, pick a server, switch features on/off and
set roles and channels. Runs inside the bot process on 127.0.0.1; Caddy puts HTTPS in front of it.

Needs in .env:  DISCORD_CLIENT_ID, DISCORD_CLIENT_SECRET, DASHBOARD_URL (e.g. https://bot.kapejkostudio.de)
In the Developer Portal -> OAuth2 -> Redirects add:  <DASHBOARD_URL>/callback
"""
import html
import logging
import os
import secrets
import time
import urllib.parse

import aiohttp
import discord
from aiohttp import web

from bot.settings import FEATURES

log = logging.getLogger("dashboard")
API = "https://discord.com/api/v10"
MANAGE_GUILD, ADMIN = 0x20, 0x8
SESSION_HOURS = 12
PERMISSIONS = 268553280   # manage roles, view channels, send, embed, attach, read history, add reactions

FEATURE_TEXT = {
    "verify": ("Verification", "Members press a button and get the verified role. Post it with /setup_verify."),
    "roles": ("Role picker", "Members pick regions or interests from a dropdown. Post it with /setup_roles."),
    "market": ("Market", "Price lists per region, /trade log, /leaderboard and /export to Excel."),
    "matcher": ("Trade matcher", "Reads O: (offer) and F: (looking for) posts and privately tells only the people who fit."),
}

CSS = """
:root{--bg:#050505;--panel:#121216;--line:#26262c;--text:#eeeef0;--muted:#9a9aa2;--gold:#e5b567;--ok:#5fd38d}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
a{color:var(--gold)}header{display:flex;justify-content:space-between;align-items:center;padding:14px 22px;border-bottom:1px solid var(--line)}
header b{letter-spacing:.02em}main{max-width:900px;margin:0 auto;padding:28px 22px 60px}
h1{font-size:2rem;margin:.2em 0 .4em}h2{font-size:1.1rem;margin:1.6em 0 .6em;color:var(--gold);text-transform:uppercase;letter-spacing:.06em}
.muted{color:var(--muted)}.btn{display:inline-block;padding:.6em 1.1em;border:1px solid var(--gold);border-radius:10px;color:var(--gold);
text-decoration:none;background:none;font:inherit;cursor:pointer}.btn.fill{background:var(--gold);color:#111;font-weight:600}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:12px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:16px;display:flex;flex-direction:column;gap:.6em}
.card img{width:48px;height:48px;border-radius:50%}.row{display:flex;gap:12px;align-items:center}
.feat{display:flex;gap:12px;align-items:flex-start}.feat input{width:20px;height:20px;margin-top:3px}
label.chk{display:inline-flex;gap:6px;align-items:center;margin:0 14px 8px 0}
input[type=text],input[type=number],select,textarea{width:100%;background:#0b0b0e;color:var(--text);border:1px solid var(--line);border-radius:8px;padding:.55em}
.ok{border:1px solid var(--ok);color:var(--ok);padding:.6em 1em;border-radius:10px}.stats{display:flex;gap:24px;flex-wrap:wrap}
.stats div b{display:block;font-size:1.5rem}footer{color:var(--muted);text-align:center;font-size:.85rem;padding:30px}
.brand{color:inherit;text-decoration:none}input[type=checkbox]{accent-color:var(--gold)}.save{margin-top:24px}
.noicon{width:48px;height:48px;border-radius:50%;background:#26262c;display:grid;place-items:center;font-weight:700;flex:none}
"""


def can_manage(permissions: int) -> bool:
    return bool(int(permissions) & (MANAGE_GUILD | ADMIN))


def parse_form(form, guild_roles: set[str], guild_channels: set[int]) -> dict:
    """Turn the posted form into settings. Only roles/channels that really exist on the server are kept."""
    return {
        **{f: form.get("f_" + f) == "on" for f in FEATURES},
        "verified_role": form.get("verified_role", "") if form.get("verified_role", "") in guild_roles else "Verified",
        "pick_roles": [r for r in form.getall("pick_roles", []) if r in guild_roles],
        "trade_channels": [int(c) for c in form.getall("trade_channels", []) if c.isdigit() and int(c) in guild_channels],
        "max_age_days": int(form.get("max_age_days", "14")) if form.get("max_age_days", "14").isdigit() else 14,
        "welcome_text": form.get("welcome_text", ""),
    }


class Sessions:
    """In memory. A restart just means logging in again – no tokens are kept on disk."""

    def __init__(self):
        self.data: dict[str, dict] = {}

    def new(self, info: dict) -> str:
        sid = secrets.token_urlsafe(32)
        self.data[sid] = {**info, "csrf": secrets.token_urlsafe(24), "expires": time.time() + SESSION_HOURS * 3600}
        return sid

    def get(self, sid: str | None) -> dict | None:
        s = self.data.get(sid or "")
        if s and s["expires"] < time.time():
            self.data.pop(sid, None)
            return None
        return s

    def drop(self, sid: str | None):
        self.data.pop(sid or "", None)


def e(x) -> str:
    return html.escape(str(x), quote=True)


class Dashboard:
    def __init__(self, bot):
        self.bot = bot
        self.client_id = os.getenv("DISCORD_CLIENT_ID", "")
        self.secret = os.getenv("DISCORD_CLIENT_SECRET", "")
        self.base = os.getenv("DASHBOARD_URL", "http://127.0.0.1:8080").rstrip("/")
        self.secure = self.base.startswith("https://")
        self.sessions = Sessions()
        self.states: dict[str, float] = {}
        self.app = web.Application(middlewares=[self.headers])
        self.app.add_routes([web.get("/", self.home), web.get("/style.css", self.css), web.get("/login", self.login),
                             web.get("/callback", self.callback), web.get("/logout", self.logout),
                             web.get("/g/{gid}", self.guild_page), web.post("/g/{gid}", self.guild_save),
                             web.get("/health", self.health)])
        self.runner = None

    @property
    def enabled(self) -> bool:
        return bool(self.client_id and self.secret)

    async def start(self):
        if not self.enabled:
            log.warning("Dashboard off: DISCORD_CLIENT_ID / DISCORD_CLIENT_SECRET missing in .env")
            return
        self.runner = web.AppRunner(self.app)
        await self.runner.setup()
        host, port = os.getenv("DASHBOARD_HOST", "127.0.0.1"), int(os.getenv("DASHBOARD_PORT", "8080"))
        await web.TCPSite(self.runner, host, port).start()
        log.info("Dashboard on http://%s:%d (public: %s)", host, port, self.base)

    async def stop(self):
        if self.runner:
            await self.runner.cleanup()

    # ------------------------------------------------------------------ helpers
    @web.middleware
    async def headers(self, request, handler):
        resp = await handler(request)
        resp.headers.update({"Content-Security-Policy": "default-src 'self'; img-src 'self' https://cdn.discordapp.com; frame-ancestors 'none'",
                             "X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin"})
        return resp

    def session(self, request) -> dict | None:
        return self.sessions.get(request.cookies.get("sid"))

    def page(self, title: str, body: str, s: dict | None = None) -> web.Response:
        right = (f'<span class="muted">{e(s["name"])}</span> &nbsp;<a href="/logout">Log out</a>' if s
                 else '<a class="btn" href="/login">Log in with Discord</a>')
        doc = (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
               f'<title>{e(title)} – Kapejko Discord Bot</title><link rel="stylesheet" href="/style.css"></head><body>'
               f'<header><a class="brand" href="/"><b>KAPEJKO DISCORD BOT</b> <span class="muted">dashboard</span></a>'
               f'<span>{right}</span></header><main>{body}</main>'
               f'<footer>Kapejko Studios · <a href="https://kapejkostudio.de/projects/discord-bot/">About the bot</a> · '
               f'<a href="https://kapejkostudio.de/datenschutz">Datenschutz</a> · <a href="https://kapejkostudio.de/impressum">Impressum</a></footer></body></html>')
        return web.Response(text=doc, content_type="text/html")

    def invite_url(self, guild_id: int | None = None) -> str:
        q = {"client_id": self.client_id, "permissions": PERMISSIONS, "scope": "bot applications.commands"}
        if guild_id:
            q.update(guild_id=guild_id, disable_guild_select="true")
        return "https://discord.com/oauth2/authorize?" + urllib.parse.urlencode(q)

    async def member_can_manage(self, guild: discord.Guild, user_id: int) -> bool:
        """The real check, asked from Discord through the bot – not from the browser."""
        member = guild.get_member(user_id)
        if member is None:
            try:
                member = await guild.fetch_member(user_id)
            except discord.HTTPException:
                return False
        return member.guild_permissions.manage_guild or member.guild_permissions.administrator

    # ------------------------------------------------------------------ routes
    async def css(self, _):
        return web.Response(text=CSS, content_type="text/css", headers={"Cache-Control": "max-age=3600"})

    async def health(self, _):
        return web.json_response({"ok": True, "guilds": len(self.bot.guilds)})

    async def home(self, request):
        s = self.session(request)
        if not s:
            body = ('<h1>One bot for your trading server.</h1><p class="muted">Verification, role picker, price lists, trade log, '
                    'leaderboard and a trade matcher that privately tells people when an offer fits. Log in to set it up.</p>'
                    '<p><a class="btn fill" href="/login">Log in with Discord</a> &nbsp; '
                    f'<a class="btn" href="{e(self.invite_url())}">Add to a server</a></p>')
            return self.page("Dashboard", body)
        cards = []
        bot_ids = {g.id for g in self.bot.guilds}
        for g in sorted(s["guilds"], key=lambda g: (int(g["id"]) not in bot_ids, g["name"].lower())):
            gid = int(g["id"])
            icon = (f'<img alt="" src="https://cdn.discordapp.com/icons/{gid}/{e(g["icon"])}.png?size=96">' if g.get("icon")
                    else f'<span class="noicon">{e(g["name"][:1].upper())}</span>')
            action = (f'<a class="btn fill" href="/g/{gid}">Settings</a>' if gid in bot_ids
                      else f'<a class="btn" href="{e(self.invite_url(gid))}">Add bot</a>')
            cards.append(f'<div class="card"><div class="row">{icon}<b>{e(g["name"])}</b></div>{action}</div>')
        body = ('<h1>Your servers</h1><p class="muted">Servers where you can manage the server. After adding the bot, '
                'reload this page.</p><div class="grid">' + ("".join(cards) or '<p class="muted">No servers where you have “Manage Server”.</p>') + "</div>")
        return self.page("Your servers", body, s)

    async def login(self, _):
        if not self.enabled:
            return web.Response(text="Dashboard is not configured yet.", status=503)
        state = secrets.token_urlsafe(24)
        now = time.time()
        self.states = {k: v for k, v in self.states.items() if v > now} | {state: now + 600}
        q = {"client_id": self.client_id, "redirect_uri": self.base + "/callback", "response_type": "code",
             "scope": "identify guilds", "state": state, "prompt": "none"}
        resp = web.HTTPFound("https://discord.com/oauth2/authorize?" + urllib.parse.urlencode(q))
        resp.set_cookie("st", state, max_age=600, httponly=True, secure=self.secure, samesite="Lax")
        raise resp

    async def callback(self, request):
        state, code = request.query.get("state", ""), request.query.get("code", "")
        if not code or not state or state != request.cookies.get("st") or self.states.pop(state, 0) < time.time():
            return self.page("Login failed", '<h1>Login failed</h1><p><a href="/login">Try again</a></p>')
        async with aiohttp.ClientSession() as http:
            async with http.post(API + "/oauth2/token", data={
                    "client_id": self.client_id, "client_secret": self.secret, "grant_type": "authorization_code",
                    "code": code, "redirect_uri": self.base + "/callback"}) as r:
                if r.status != 200:
                    log.warning("token exchange failed: %s", r.status)
                    return self.page("Login failed", '<h1>Login failed</h1><p><a href="/login">Try again</a></p>')
                token = (await r.json())["access_token"]
            auth = {"Authorization": "Bearer " + token}
            async with http.get(API + "/users/@me", headers=auth) as r:
                me = await r.json()
            async with http.get(API + "/users/@me/guilds", headers=auth) as r:
                guilds = await r.json() if r.status == 200 else []
        info = {"user_id": int(me["id"]), "name": me.get("global_name") or me.get("username", "?"),
                "guilds": [{"id": g["id"], "name": g["name"], "icon": g.get("icon")} for g in guilds
                           if g.get("owner") or can_manage(g.get("permissions", 0))]}
        resp = web.HTTPFound("/")
        resp.set_cookie("sid", self.sessions.new(info), max_age=SESSION_HOURS * 3600, httponly=True, secure=self.secure, samesite="Lax")
        resp.del_cookie("st")
        raise resp      # the Discord access token is not kept

    async def logout(self, request):
        self.sessions.drop(request.cookies.get("sid"))
        resp = web.HTTPFound("/")
        resp.del_cookie("sid")
        raise resp

    async def _guild_or_deny(self, request):
        s = self.session(request)
        if not s:
            raise web.HTTPFound("/login")
        gid = request.match_info["gid"]
        guild = self.bot.get_guild(int(gid)) if gid.isdigit() else None
        if guild is None or not await self.member_can_manage(guild, s["user_id"]):
            raise web.HTTPForbidden(text="You need “Manage Server” on that server, and the bot must be in it.")
        return s, guild

    async def guild_page(self, request):
        s, guild = await self._guild_or_deny(request)
        cfg = self.bot.settings.get(guild.id)
        roles = [r for r in reversed(guild.roles) if not r.is_default() and not r.managed]
        channels = [c for c in guild.text_channels]
        feats = "".join(
            f'<label class="card feat"><input type="checkbox" name="f_{f}"{" checked" if cfg[f] else ""}>'
            f'<span><b>{e(FEATURE_TEXT[f][0])}</b><br><span class="muted">{e(FEATURE_TEXT[f][1])}</span></span></label>' for f in FEATURES)
        role_opts = "".join(f'<option{" selected" if r.name == cfg["verified_role"] else ""}>{e(r.name)}</option>' for r in roles)
        picks = "".join(f'<label class="chk"><input type="checkbox" name="pick_roles" value="{e(r.name)}"'
                        f'{" checked" if r.name in cfg["pick_roles"] else ""}>{e(r.name)}</label>' for r in roles)
        chans = "".join(f'<label class="chk"><input type="checkbox" name="trade_channels" value="{c.id}"'
                        f'{" checked" if c.id in cfg["trade_channels"] else ""}>#{e(c.name)}</label>' for c in channels)
        st = self.bot.db.stats(guild.id)
        open_l, all_l = self.bot.store.counts(guild.id)
        saved = '<p class="ok">Saved. Changed the picker roles? Run /setup_roles again in Discord.</p>' if request.query.get("saved") else ""
        body = f"""<p><a href="/">← Your servers</a></p><h1>{e(guild.name)}</h1>{saved}
<div class="stats"><div><b>{guild.member_count or 0}</b><span class="muted">members</span></div>
<div><b>{st['trades']}</b><span class="muted">logged trades</span></div><div><b>{st['volume']}</b><span class="muted">trade volume</span></div>
<div><b>{open_l}</b><span class="muted">open O:/F: posts</span></div><div><b>{all_l}</b><span class="muted">posts in total</span></div></div>
<form method="post"><input type="hidden" name="csrf" value="{e(s['csrf'])}">
<h2>Features</h2><div class="grid">{feats}</div>
<h2>Verification</h2><p class="muted">Role that members get after pressing the button.</p><select name="verified_role">{role_opts}</select>
<p class="muted">Text above the button</p><textarea name="welcome_text" rows="3">{e(cfg['welcome_text'])}</textarea>
<h2>Role picker</h2><p class="muted">Roles members can pick themselves (max 25). The bot's own role must be above them in Server Settings → Roles.</p>{picks or '<p class="muted">No roles yet.</p>'}
<h2>Trade matcher</h2><p class="muted">Channels where O:/F: posts are read without pinging the bot. In other channels people mention the bot.</p>{chans}
<p class="muted">Posts older than this many days are ignored</p><input type="number" name="max_age_days" min="1" max="90" value="{cfg['max_age_days']}">
<p class="save"><button class="btn fill">Save</button></p></form>"""
        return self.page(guild.name, body, s)

    async def guild_save(self, request):
        s, guild = await self._guild_or_deny(request)
        form = await request.post()
        if not secrets.compare_digest(form.get("csrf", ""), s["csrf"]):
            raise web.HTTPForbidden(text="Form expired, reload the page.")
        values = parse_form(form, {r.name for r in guild.roles}, {c.id for c in guild.text_channels})
        self.bot.settings.save(guild.id, values)
        log.info("settings of %s changed by %s", guild.id, s["user_id"])
        raise web.HTTPFound(f"/g/{guild.id}?saved=1")
