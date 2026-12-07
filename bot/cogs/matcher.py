"""Trade matcher (was bot 2): reads O: (offer) / F: (for) posts and privately tells only the people who fit."""
import logging

import discord
from discord import app_commands
from discord.ext import commands, tasks

from bot.cogs import feature_on
from bot.trade.parser import parse
from bot.trade.store import Match

log = logging.getLogger("matcher")
MAX_NOTIFY = 10   # never message more than 10 people for one post


def fmt(items: list[str]) -> str:
    return ", ".join(f"**{i}**" for i in items)


class Matcher(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.store = bot.store
        self.cleanup.start()

    def cog_unload(self):
        self.cleanup.cancel()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return await feature_on(interaction, "matcher")

    @tasks.loop(hours=6)
    async def cleanup(self):
        n = self.store.expire_old()        # global limit 90 days; each server's own limit applies when matching
        if n:
            log.info("expired %d old listings", n)

    @commands.Cog.listener()
    async def on_message(self, msg: discord.Message):
        if msg.author.bot or not msg.guild:
            return
        cfg = self.bot.settings.get(msg.guild.id)
        if not cfg["matcher"]:
            return
        pinged = self.bot.user in msg.mentions
        if not pinged and msg.channel.id not in cfg["trade_channels"]:
            return
        offers, wants = parse(msg.content)
        if not offers and not wants:
            if pinged:
                await self.dm(msg.author, "Write your trade like this:\n```O: what you offer\nF: what you want for it```")
            return
        lid = self.store.add(msg.guild.id, msg.author.id, offers, wants, msg.jump_url)
        matches = self.store.find_matches(lid, max_age_days=cfg["max_age_days"])[:MAX_NOTIFY]
        try:
            await msg.add_reaction("✅" if matches else "📝")   # small public sign, no names
        except discord.HTTPException:
            pass
        if matches:
            await self.notify(msg, lid, matches)

    async def notify(self, msg: discord.Message, lid: int, matches: list[Match]):
        poster, lines = msg.author, []
        for m in matches:
            other = msg.guild.get_member(m.user_id) or await self.bot.fetch_user(m.user_id)
            tag = "⭐ perfect match" if m.perfect else "match"
            text = f"**{tag}** in **{msg.guild.name}** – {poster.mention} just posted a trade:\n"
            if m.they_want:
                text += f"• they offer {fmt(m.they_want)}, which you are looking for\n"
            if m.they_give:
                text += f"• they want {fmt(m.they_give)}, which you offer\n"
            await self.dm(other, text + f"Post: {msg.jump_url}")
            part = ([f"offers {fmt(m.they_give)}"] if m.they_give else []) + ([f"wants {fmt(m.they_want)}"] if m.they_want else [])
            lines.append(f"• {other.mention} {' and '.join(part)}" + (" ⭐" if m.perfect else "") + (f" – {m.jump_url}" if m.jump_url else ""))
        await self.dm(poster, f"Your trade #{lid} fits {len(matches)} other post(s) in **{msg.guild.name}**:\n" + "\n".join(lines))

    async def dm(self, user: discord.abc.User, text: str):
        """Private message with the @silent flag: only that user sees it, and it does not buzz their phone."""
        try:
            await user.send(text[:1990], silent=True, allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException:
            log.info("cannot DM %s (DMs closed)", user)

    @app_commands.command(description="Show your open trade posts")
    async def mytrades(self, interaction: discord.Interaction):
        rows = self.store.user_listings(interaction.guild_id, interaction.user.id)
        if not rows:
            await interaction.response.send_message("You have no open trades. Post one with `O:` and `F:`.", ephemeral=True)
            return
        text = "\n".join(f"**#{lid}** O: {', '.join(o) or '–'} | F: {', '.join(w) or '–'}" for lid, o, w in rows[:20])
        await interaction.response.send_message(text, ephemeral=True)

    @app_commands.command(description="Close one of your trade posts (traded or no longer wanted)")
    async def done(self, interaction: discord.Interaction, trade_id: int):
        ok = self.store.close(trade_id, interaction.user.id)
        await interaction.response.send_message(f"Trade #{trade_id} closed." if ok else "That is not one of your open trades.", ephemeral=True)

    @app_commands.command(description="Find matches for one of your open trades again")
    async def matches(self, interaction: discord.Interaction, trade_id: int):
        mine = [r for r in self.store.user_listings(interaction.guild_id, interaction.user.id) if r[0] == trade_id]
        if not mine:
            await interaction.response.send_message("That is not one of your open trades.", ephemeral=True)
            return
        days = self.bot.settings.get(interaction.guild_id)["max_age_days"]
        found = self.store.find_matches(trade_id, max_age_days=days)[:MAX_NOTIFY]
        if not found:
            await interaction.response.send_message("No matches yet – you get a private message as soon as someone fits.", ephemeral=True)
            return
        text = "\n".join(f"• <@{m.user_id}> offers {', '.join(m.they_give) or '–'} / wants {', '.join(m.they_want) or '–'}"
                         + (" ⭐" if m.perfect else "") for m in found)
        await interaction.response.send_message(text, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())


async def setup(bot):
    await bot.add_cog(Matcher(bot))
