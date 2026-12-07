"""Price lists per region, trade log, leaderboard and Excel export."""
import io

import discord
from discord import app_commands
from discord.ext import commands
from openpyxl import Workbook

from bot.cogs import feature_on


class Market(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return await feature_on(interaction, "market")

    price = app_commands.Group(name="price", description="Price lists per region")

    @price.command(name="set", description="Set the price of an item in a region (traders only)")
    @app_commands.default_permissions(manage_messages=True)
    async def price_set(self, interaction: discord.Interaction, region: str, item: str, price: float):
        try:
            self.db.set_price(interaction.guild_id, region, item, price, interaction.user.id)
        except ValueError as err:
            await interaction.response.send_message(f"Not saved: {err}", ephemeral=True)
            return
        await interaction.response.send_message(f"{item} in {region}: {price:.2f}", ephemeral=True)

    @price.command(name="list", description="Show the price list of a region")
    async def price_list(self, interaction: discord.Interaction, region: str):
        rows = self.db.prices(interaction.guild_id, region)
        if not rows:
            known = ", ".join(self.db.regions(interaction.guild_id)) or "none yet"
            await interaction.response.send_message(f"No prices for '{region}'. Regions: {known}", ephemeral=True)
            return
        lines = [f"`{r['item']:<20}` {r['price']:>9.2f}" for r in rows]
        embed = discord.Embed(title=f"Prices – {region.upper()}", description="\n".join(lines[:40]))
        await interaction.response.send_message(embed=embed)

    @app_commands.command(description="Log a trade you made")
    async def trade(self, interaction: discord.Interaction, region: str, item: str,
                    quantity: app_commands.Range[int, 1, 100000], price: float):
        try:
            trade_id = self.db.log_trade(interaction.guild_id, interaction.user.id, region, item, quantity, price)
        except ValueError as err:
            await interaction.response.send_message(f"Not saved: {err}", ephemeral=True)
            return
        await interaction.response.send_message(
            f"Trade #{trade_id} logged: {quantity} × {item} for {price:.2f} ({region}).")

    @app_commands.command(description="Top traders by trade volume")
    async def leaderboard(self, interaction: discord.Interaction):
        rows = self.db.leaderboard(interaction.guild_id, 10)
        if not rows:
            await interaction.response.send_message("No trades yet.")
            return
        lines = [f"**{i}.** <@{r['user_id']}> – {r['volume']:.2f} ({r['trades']} trades)" for i, r in enumerate(rows, 1)]
        await interaction.response.send_message(embed=discord.Embed(title="Leaderboard", description="\n".join(lines)),
                                                allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(description="Download all trades as an Excel file (moderators)")
    @app_commands.default_permissions(manage_guild=True)
    async def export(self, interaction: discord.Interaction):
        wb = Workbook()
        ws = wb.active
        ws.title = "Trades"
        ws.append(["ID", "User ID", "Region", "Item", "Quantity", "Price", "Created (UTC)"])
        for r in self.db.all_trades(interaction.guild_id):
            ws.append(list(r))
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        await interaction.response.send_message(file=discord.File(buf, "trades.xlsx"), ephemeral=True)


async def setup(bot):
    await bot.add_cog(Market(bot))
