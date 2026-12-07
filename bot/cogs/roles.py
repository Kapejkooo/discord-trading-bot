"""Role picker: members choose their region / interests from a dropdown. The roles are set in the dashboard."""
import discord
from discord import app_commands
from discord.ext import commands

from bot.cogs import feature_on


class RoleSelect(discord.ui.Select):
    def __init__(self, names: list[str] | None = None):
        names = names or ["-"]                       # placeholder when registered at start-up
        super().__init__(placeholder="Choose your roles", min_values=0, max_values=len(names),
                         options=[discord.SelectOption(label=n[:100]) for n in names], custom_id="roles:pick")

    async def callback(self, interaction: discord.Interaction):
        if not await feature_on(interaction, "roles"):
            return
        allowed = interaction.client.settings.get(interaction.guild.id)["pick_roles"]
        wanted = set(self.values)
        member, added, removed = interaction.user, [], []
        for name in allowed:
            role = discord.utils.get(interaction.guild.roles, name=name)
            if role is None:
                continue
            if name in wanted and role not in member.roles:
                await member.add_roles(role, reason="Role picker")
                added.append(name)
            elif name not in wanted and role in member.roles:
                await member.remove_roles(role, reason="Role picker")
                removed.append(name)
        text = (["Added: " + ", ".join(added)] if added else []) + (["Removed: " + ", ".join(removed)] if removed else [])
        await interaction.response.send_message("\n".join(text) or "Nothing changed.", ephemeral=True)


class RoleView(discord.ui.View):
    def __init__(self, names: list[str] | None = None):
        super().__init__(timeout=None)
        self.add_item(RoleSelect(names))


class Roles(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        bot.add_view(RoleView())

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return await feature_on(interaction, "roles")

    @app_commands.command(description="Post the role picker in this channel")
    @app_commands.default_permissions(manage_roles=True)
    async def setup_roles(self, interaction: discord.Interaction):
        names = [n for n in self.bot.settings.get(interaction.guild.id)["pick_roles"]
                 if discord.utils.get(interaction.guild.roles, name=n)]
        if not names:
            await interaction.response.send_message("None of the picker roles exist on this server. Set them in the dashboard first.", ephemeral=True)
            return
        await interaction.channel.send("Pick your roles:", view=RoleView(names))
        await interaction.response.send_message("Role picker posted. Changed the roles in the dashboard? Run this again.", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(Roles(bot))
