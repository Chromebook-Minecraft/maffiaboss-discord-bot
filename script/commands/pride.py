import os
import re
from datetime import timedelta

import discord
from discord import app_commands
from discord.ext import commands, tasks


class WeeklyPoll(commands.GroupCog, group_name="botc", group_description="Admin-kommandon gällande botc poll/script hantering."):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.channel = None

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if not message.guild:
            return

        if message.channel.id != self.channel:
            return

        await message.add_reaction("🏳️‍🌈")

    @app_commands.command(name="set_script_channel", description="Ändra script kanal **rensar script databas**")
    async def set_announcement_channel(self, interaction: discord.Interaction, script_channel: discord.TextChannel):
        if self.channel == script_channel.id:
            return await interaction.response.send_message(f"{script_channel} är redan vald", ephemeral=True)

        self.channel = script_channel.id

        await interaction.response.send_message(f"Ändrade annoucement kanal for pridereactions till {script_channel}", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(WeeklyPoll(bot))