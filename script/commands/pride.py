import sys
from pathlib import Path

import aiofiles
import discord
from discord import app_commands
from discord.ext import commands

DATA_DIR = Path(__file__).parent.parent.parent / "data"
PRIDE = DATA_DIR / "pride.txt"


@app_commands.default_permissions(administrator=True)
class Pride(commands.GroupCog, group_name="pride", group_description="🏳️‍🌈"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.channel = None
        self.ensure_files()

    def ensure_files(self):
        DATA_DIR.mkdir(exist_ok=True)
        
        if not PRIDE.exists():
            print("[PRIDE] No pride channel file found.")
            PRIDE.touch(exist_ok=True)
        elif not PRIDE.is_file():
            print(f"[FATAL] [PRIDE] Pride channel file occupied: {PRIDE}")
            sys.exit(1)
        else:
            with open(PRIDE, 'r') as f:
                self.channel = int(f.read())

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if not message.guild:
            return

        if message.channel.id != self.channel:
            return

        await message.add_reaction("🏳️‍🌈")

    @app_commands.command(name="set_announcement_channel", description="Ändra announcement kanal")
    async def set_announcement_channel(self, interaction: discord.Interaction, announcement_channel: discord.TextChannel):
        if self.channel == announcement_channel.id:
            return await interaction.response.send_message(f"{announcement_channel} är redan vald", ephemeral=True)

        self.channel = announcement_channel.id
        async with aiofiles.open(PRIDE, 'w') as f:
            await f.write(str(self.channel))

        await interaction.response.send_message(f"Ändrade annoucement kanal for pride-reactions till {announcement_channel}", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(Pride(bot))
