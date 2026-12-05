"""Start the bot:  python -m bot.main   (reads the token from .env)"""
import logging
import os
from pathlib import Path

import discord
from discord.ext import commands
from dotenv import load_dotenv

from bot.db import Database

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

COGS = ["bot.cogs.verify", "bot.cogs.roles", "bot.cogs.market"]


class TradingBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.members = True  # needed to give roles
        super().__init__(command_prefix="!", intents=intents)
        Path("data").mkdir(exist_ok=True)
        self.db = Database(os.getenv("DB_PATH", "data/bot.sqlite"))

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

    async def on_ready(self):
        logging.info("Logged in as %s", self.user)


def main():
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise SystemExit("DISCORD_TOKEN is missing. Copy .env.example to .env and put your bot token in it.")
    TradingBot().run(token, log_handler=None)


if __name__ == "__main__":
    main()
