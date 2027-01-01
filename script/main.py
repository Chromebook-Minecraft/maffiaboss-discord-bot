import os
from pathlib import Path

import discord
from aiofiles import os as aos
from discord.ext import commands
from dotenv import load_dotenv

DATA_DIR = Path(__file__).parent.parent / "data"
COMMANDS_DIR = Path(__file__).parent / "commands"

load_dotenv()
token = os.getenv("TOKEN")

assert token

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

class MaffiaBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="/", intents=intents)

    async def setup_hook(self):
        await aos.makedirs(DATA_DIR, exist_ok=True)
        for file in COMMANDS_DIR.glob("*.py"):
            if file.stem.startswith("_"):
                continue
            await self.load_extension(f"commands.{file.stem}")

        synced = await self.tree.sync()
        print(f"Synced {len(synced)} command(s)")

client = MaffiaBot()

@client.event
async def on_ready():
    print(f"Maffia Bot has successfully logged in as: {client.user}")
    print("Bot is now online!")

@client.tree.error
async def on_app_command_error(interaction, error):
    if isinstance(error, commands.MissingPermissions):
        await interaction.response.send_message(error, ephemeral=True)
    else: raise error

client.run(token)
