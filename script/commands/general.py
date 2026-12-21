import random

import discord
from discord import app_commands
from discord.ext import commands


class Commands(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="ping", description="Kollar min reaktionsförmåga")
    async def ping(self, interaction: discord.Interaction):
        latency_ms = round(self.bot.latency * 1000)
        await interaction.response.send_message(f"Pong! Jag reagerade på: {latency_ms} millisekunder!", ephemeral=True)

    @app_commands.command(name="coinflip", description="Singlar slant")
    async def coinflip(self, interaction: discord.Interaction):
        result = random.choice(["krona", "klave"])
        await interaction.response.send_message(f"Det blev **{result}**!")


async def setup(bot: commands.Bot):
    await bot.add_cog(Commands(bot))
