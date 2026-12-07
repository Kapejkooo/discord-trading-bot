import discord


async def feature_on(interaction: discord.Interaction, feature: str) -> bool:
    """Every cog asks this first: is the feature switched on in the dashboard for this server?"""
    if interaction.guild is None:
        await interaction.response.send_message("Use this inside a server.", ephemeral=True)
        return False
    if interaction.client.settings.get(interaction.guild.id)[feature]:
        return True
    await interaction.response.send_message("This feature is switched off on this server (dashboard).", ephemeral=True)
    return False
