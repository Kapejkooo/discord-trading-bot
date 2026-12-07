"""Verification: new members press a button and get the verified role (name set in the dashboard)."""
import discord
from discord import app_commands
from discord.ext import commands

from bot.cogs import feature_on


class VerifyView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)  # persistent: keeps working after a restart

    @discord.ui.button(label="I have read the rules", style=discord.ButtonStyle.success, custom_id="verify:accept")
    async def accept(self, interaction: discord.Interaction, _: discord.ui.Button):
        if not await feature_on(interaction, "verify"):
            return
        name = interaction.client.settings.get(interaction.guild.id)["verified_role"]
        role = discord.utils.get(interaction.guild.roles, name=name)
        if role is None:
            await interaction.response.send_message(f"The role '{name}' does not exist yet. Please tell a moderator.", ephemeral=True)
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

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return await feature_on(interaction, "verify")

    @app_commands.command(description="Post the verification button in this channel")
    @app_commands.default_permissions(manage_guild=True)
    async def setup_verify(self, interaction: discord.Interaction):
        text = self.bot.settings.get(interaction.guild.id)["welcome_text"]
        await interaction.channel.send(embed=discord.Embed(title="Welcome!", description=text), view=VerifyView())
        await interaction.response.send_message("Verification message posted.", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(Verify(bot))
