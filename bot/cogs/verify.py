"""Verification: new members press a button and get the 'Verified' role."""
import os

import discord
from discord import app_commands
from discord.ext import commands

ROLE_NAME = os.getenv("VERIFIED_ROLE", "Verified")


class VerifyView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)  # persistent: keeps working after a restart

    @discord.ui.button(label="I have read the rules", style=discord.ButtonStyle.success, custom_id="verify:accept")
    async def accept(self, interaction: discord.Interaction, _: discord.ui.Button):
        role = discord.utils.get(interaction.guild.roles, name=ROLE_NAME)
        if role is None:
            await interaction.response.send_message(f"The role '{ROLE_NAME}' does not exist yet. Please tell a moderator.", ephemeral=True)
            return
        if role in interaction.user.roles:
            await interaction.response.send_message("You are already verified.", ephemeral=True)
            return
        await interaction.user.add_roles(role, reason="Pressed the verify button")
        await interaction.response.send_message("Welcome! You are verified now.", ephemeral=True)


class Verify(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        bot.add_view(VerifyView())

    @app_commands.command(description="Post the verification button in this channel")
    @app_commands.default_permissions(manage_guild=True)
    async def setup_verify(self, interaction: discord.Interaction):
        embed = discord.Embed(title="Welcome!", description="Read the rules, then press the button to unlock the server.")
        await interaction.channel.send(embed=embed, view=VerifyView())
        await interaction.response.send_message("Verification message posted.", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(Verify(bot))
