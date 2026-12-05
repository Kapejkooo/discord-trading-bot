# Discord Trading Bot

A bot for a trading community on Discord. I ran a trading community with 1,200+ members from 2018 to 2023;
the old bot was lost with a laptop, so this is a clean rebuild with tests.

**Invite it:** https://kapejkostudio.de/projects/discord-bot/

## What it does

| Command | Who | What |
| --- | --- | --- |
| `/setup_verify` | admins | posts a "I have read the rules" button – pressing it gives the `Verified` role |
| `/setup_roles` | admins | posts a dropdown to pick roles (regions, buyer/seller) |
| `/price set <region> <item> <price>` | traders | sets a price in the regional price list |
| `/price list <region>` | everyone | shows the price list of a region |
| `/trade <region> <item> <quantity> <price>` | everyone | logs a trade |
| `/leaderboard` | everyone | top 10 traders by trade volume |
| `/export` | admins | all trades as an Excel file |

Buttons and dropdowns keep working after a restart (persistent views).

## Tech

- Python 3.12, [discord.py](https://discordpy.readthedocs.io/) 2 with slash commands
- SQLite (`bot/db.py`) – no Discord code in there, so it is tested on its own with **pytest**
- Excel export with openpyxl
- Docker image, GitHub Actions runs the tests and builds the image on every push

```
bot/
  main.py          start, loads the cogs, syncs slash commands
  db.py            prices + trades in SQLite
  cogs/verify.py   verification button
  cogs/roles.py    role picker
  cogs/market.py   prices, trades, leaderboard, export
tests/test_db.py
```

## Run it

1. Create an application at https://discord.com/developers/applications → **Bot** → copy the token.
   Turn on **Server Members Intent**.
2. `cp .env.example .env` and put the token in `.env` (never commit it).
3. Create the roles `Verified`, `EU`, `NA`, ... on your server and put the bot's role above them.
4. Start it:

```bash
pip install -r requirements.txt
python -m bot.main
# or
docker build -t trading-bot . && docker run --env-file .env -v $PWD/data:/app/data trading-bot
```

Tests: `pip install -r requirements-dev.txt && python -m pytest`

## Hosting

Any small Linux server works (for example a 4 € VPS):
install Docker, copy the folder and `.env`, then
`docker run -d --restart unless-stopped --env-file .env -v /opt/bot-data:/app/data trading-bot`.

MIT licence – Kacper Nowochodzki
