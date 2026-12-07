# Kapejko Bot – Discord bot for trading communities

One bot, set up from a web dashboard (log in with Discord, like Dyno):

| Feature | What it does | Commands |
|---|---|---|
| **Verification** | members press a button and get the verified role | `/setup_verify` |
| **Role picker** | members pick regions / interests from a dropdown | `/setup_roles` |
| **Market** | price lists per region, trade log, leaderboard, Excel export | `/price set`, `/price list`, `/trade`, `/leaderboard`, `/export` |
| **Trade matcher** | reads `O:` (offer) and `F:` (looking for) posts and **privately** tells only the people who fit | `/mytrades`, `/matches`, `/done` |

Every server has its own settings and data – servers never see each other's prices or trades.
Features can be switched off per server in the dashboard.

Trade post example:
```
O: AK Redline, 2x gold bar
F: Karambit
```
If someone else posted `O: Karambit` or `F: gold bar`, both get a silent private message with the link.

Add the bot and open the dashboard: https://kapejkostudio.de/projects/discord-bot/

## Tech
- Python 3.12, discord.py 2 (slash commands, persistent buttons/dropdowns), SQLite
- Dashboard: aiohttp inside the bot process, Discord OAuth2 login, CSRF-protected forms, permissions checked through the bot
  (“Manage Server” on that server), no tokens stored; Caddy in front for HTTPS
- `bot/db.py`, `bot/settings.py`, `bot/trade/` have no Discord code and are tested on their own; the dashboard is tested
  with a fake bot – `python -m pytest`
- GitHub Actions runs the tests and builds the Docker image on every push

```
bot/main.py          start: cogs, slash commands, dashboard
bot/cogs/            verify.py · roles.py · market.py · matcher.py
bot/web.py           dashboard
bot/settings.py      per-server settings
bot/db.py            prices + trade log (per server)
bot/trade/           O:/F: parser + matching store
```

## Run it
**Windows:** double-click `start.bat` (asks for the token on first start).

**Linux server, 24/7 with dashboard:**
```
git clone https://github.com/Kapejkooo/discord-trading-bot /opt/discord-trading-bot
bash /opt/discord-trading-bot/install_server.sh
```
It asks for the bot token, the Application ID and the Client Secret, installs a systemd service (runs as its own user,
restarts on crash and after reboot) and Caddy for HTTPS. Point a DNS record (e.g. `bot.example.com`) at the server
and add `https://bot.example.com/callback` under Developer Portal → OAuth2 → Redirects.

Developer Portal → Bot: switch on **Server Members Intent** and **Message Content Intent**.

MIT License · Kacper Nowochodzki · https://kapejkostudio.de
