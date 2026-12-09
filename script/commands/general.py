import json
import os
import random
from pathlib import Path

import discord
from discord import AllowedMentions, app_commands
from discord.ext import commands

DATA_DIR = Path(__file__).parent.parent.parent / "data"
SUS_FILE = DATA_DIR / "sus_meter.json"

def load_json(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data: dict):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


class Commands(commands.Cog):
    def ensure_files(self):
        DATA_DIR.mkdir(exist_ok=True)
        if not os.path.exists(path=SUS_FILE):
            save_json(SUS_FILE, {"sus_ranges": {}, "users": {}})
        
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.ensure_files()

    @app_commands.command(name="ping", description="Kollar min reaktionsförmåga")
    async def ping(self, interaction: discord.Interaction):
        latency_ms = round(self.bot.latency * 1000)
        await interaction.response.send_message(f"Pong! Jag reagerade på: {latency_ms} millisekunder!", ephemeral=True)

    '''
    @app_commands.command(name="whisper", description="Får botten att säga något anonymt i kanalen")
    async def whisper(self, interaction: discord.Interaction, message: str):
        if isinstance(interaction.channel, discord.abc.Messageable):
            emoji = interaction.client.get_emoji(1508246687204769994) or "🔥"
            await interaction.response.send_message(f"Skickat! {emoji}", ephemeral=True)
            await interaction.channel.send(message)
        else:
            await interaction.response.send_message("Något gick fel.", ephemeral=True)
    '''

    @app_commands.command(name="sus-o-meter", description="Kollar hur stor chans det är att någon är Demonen")
    async def sus(self, interaction: discord.Interaction, member: discord.Member):
        if not self.bot.user: return await interaction.response.send_message("Något gick fel", ephemeral=True)
        
        if member.id == self.bot.user.id:
            return await interaction.response.send_message(f"{member.nick} är **100% Townsfolk** — Vad trodde du ens?")

        sus_json = load_json(SUS_FILE)
        users = sus_json.get("users", {})
        sus_alternatives = users.get(str(member.id), [])

        percent = random.choice(sus_alternatives) if sus_alternatives else random.Random(member.id).randint(50, 90)

        verdict = "Oklart?"
        sus_ranges = sus_json.get("sus_ranges", {})
        for sus_range in sus_ranges.values():
            if sus_range["lower"] <= percent <= sus_range["upper"]:
                verdict = sus_range["verdict"]

        await interaction.response.send_message(f"{member.mention} är **{percent}% Demon** — {verdict}", allowed_mentions=AllowedMentions.none())

    @app_commands.command(name="sus-o-rigg", description="Ange hur mycket demon någon är")
    @app_commands.default_permissions(administrator=True)
    async def set_user_sus(self, interaction: discord.Interaction, member: discord.Member, sus: int):
        sus_json = load_json(SUS_FILE)
        users = sus_json.get("users", {})
        user = users.get(str(member.id), [])
        
        user.append(sus)

        save_json(SUS_FILE, sus_json)
        await interaction.response.send_message(f"{member.mention} har nu fått nya demon-attributer.")

    @app_commands.command(name="coinflip", description="Singlar slant")
    async def coinflip(self, interaction: discord.Interaction):
        result = random.choice(["krona", "klave"])
        await interaction.response.send_message(f"Det blev **{result}**!")


async def setup(bot: commands.Bot):
    await bot.add_cog(Commands(bot))
