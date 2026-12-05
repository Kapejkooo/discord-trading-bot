"""Role picker: members choose their region / interests from a dropdown."""
import os

import discord
from discord import app_commands
from discord.ext import commands

# Comma separated in .env, e.g. PICK_ROLES=EU,NA,Asia,Buyer,Seller
PICK_ROLES = [r.strip() for r in os.getenv("PICK_ROLES", "EU,NA,Asia,Buyer,Seller").split(",") if r.strip()]


class RoleSelect(discord.ui.Select):
    def __init__(self):
        options = [discord.SelectOption(label=name) for name in PICK_ROLES]
        super().__init__(placeholder="Choose your roles", min_values=0, max_values=len(options),
                         options=options, custom_id="roles:pick")

    async def callback(self, interaction: discord.Interaction):
        member = interaction.user
        wanted = set(self.values)
        added, removed = [], []
        for name in PICK_ROLES:
            role = discord.utils.get(interaction.guild.roles, name=name)
            if role is None:
                continue
            if name in wanted and role not in member.roles:
                await member.add_roles(role, reason="Role picker")
                added.append(name)
            elif name not in wanted and role in member.roles:
                await member.remove_roles(role, reason="Role picker")
                removed.append(name)
        text = []
        if added:
            text.append("Added: " + ", ".join(added))
        if removed:
            text.append("Removed: " + ", ".join(removed))
        await interaction.response.send_message("\n".join(text) or "Nothing changed.", ephemeral=True)


class RoleView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(RoleSelect())


class Roles(commands.Cog):
    def __init__(self, bot: commands.Bot):
        bot.add_view(RoleView())

    @app_commands.command(description="Post the role picker in this channel")
    @app_commands.default_permissions(manage_roles=True)
    async def setup_roles(self, interaction: discord.Interaction):
        await interaction.channel.send("Pick your roles:", view=RoleView())
        await interaction.response.send_message("Role picker posted.", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(Roles(bot))
