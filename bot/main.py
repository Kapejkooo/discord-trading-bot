"""Start the bot:  python -m bot.main   (reads the token from .env)"""
import logging
import os
from pathlib import Path

import discord
from discord.ext import commands
from dotenv import load_dotenv

from bot.db import Database
from bot.settings import Settings
from bot.trade.store import Store
from bot.web import Dashboard

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

COGS = ["bot.cogs.verify", "bot.cogs.roles", "bot.cogs.market", "bot.cogs.matcher"]


class KapejkoBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.members = True          # to give roles (Server Members Intent in the Developer Portal)
        intents.message_content = True  # to read O:/F: posts (Message Content Intent in the Developer Portal)
        super().__init__(command_prefix=commands.when_mentioned, intents=intents, help_command=None)
        Path("data").mkdir(exist_ok=True)
        self.db = Database(os.getenv("DB_PATH", "data/bot.sqlite"))
        self.settings = Settings(self.db.conn)
        self.store = Store(os.getenv("TRADES_DB_PATH", "data/trades.sqlite"), max_age_days=90)
        self.dashboard = Dashboard(self)

    async def setup_hook(self):
        for cog in COGS:
            await self.load_extension(cog)
        guild_id = os.getenv("GUILD_ID")
        if guild_id:  # instant slash commands on one server while testing
            guild = discord.Object(id=int(guild_id))
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
        else:
            await self.tree.sync()
        await self.dashboard.start()

    async def close(self):
        await self.dashboard.stop()
        await super().close()

    async def on_ready(self):
        logging.info("Logged in as %s (%d servers)", self.user, len(self.guilds))


def main():
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise SystemExit("DISCORD_TOKEN is missing. Copy .env.example to .env and put your bot token in it.")
    KapejkoBot().run(token, log_handler=None)


if __name__ == "__main__":
    main()
