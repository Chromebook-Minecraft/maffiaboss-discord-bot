import datetime
import os
import random
from collections import defaultdict
from pathlib import Path

import aiofiles
import discord
import msgspec
from discord import AllowedMentions, app_commands
from discord.ext import commands

DATA_DIR = Path(__file__).parent.parent.parent / "data"
CONSTANT_DIR = Path(__file__).parent.parent.parent / "constant_data"
SUS_USERS = DATA_DIR / "sus_users.json"
SUS_RANGES = CONSTANT_DIR / "sus_ranges.json"


def load_json(decoder: msgspec.json.Decoder, path: Path) -> dict:
    with open(path, "rb", encoding="utf-8") as f:
        return decoder.decode(f.read())


def save_json(encoder: msgspec.json.Encoder, path: Path, data: dict):
    with open(path, "wb", encoding="utf-8") as f:
        f.write(msgspec.json.format(encoder.encode(data), indent=2))


class Commands(commands.Cog):
    def ensure_files(self):
        DATA_DIR.mkdir(exist_ok=True)
        CONSTANT_DIR.mkdir(parents=True, exist_ok=True)
        if not os.path.exists(path=SUS_USERS):
            save_json(self.encoder, SUS_USERS, {})
        if not os.path.exists(path=SUS_RANGES):
            print("[GENERAL] No sus-o-meter ranges detected.")
            save_json(self.encoder, SUS_RANGES, {})
        self.sus_users = defaultdict(list, load_json(self.decoder, SUS_USERS))
        self.sus_ranges = list(load_json(self.decoder, SUS_RANGES).values())


    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.encoder = msgspec.json.Encoder()
        self.decoder = msgspec.json.Decoder()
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
        if not self.bot.user:
            return await interaction.response.send_message("Något gick fel", ephemeral=True)

        if member.id == self.bot.user.id:
            return await interaction.response.send_message(f"{member.mention} är **100% Townsfolk** — Vad trodde du ens?", allowed_mentions=AllowedMentions.none())

        sus_alternatives = self.sus_users.get(str(member.id), None)

        percent = random.choice(sus_alternatives) if sus_alternatives else random.Random(member.id+datetime.date.today().day).randint(40, 95)

        verdict = "Oklart?"
        for sus_range in self.sus_ranges:
            if sus_range["lower"] <= percent <= sus_range["upper"]:
                verdict = sus_range["verdict"]

        await interaction.response.send_message(f"{member.mention} är **{percent}% Demon** — {verdict}", allowed_mentions=AllowedMentions.none())

    @app_commands.command(name="sus-o-rigg", description="Ange hur mycket demon någon är")
    @app_commands.default_permissions(administrator=True)
    async def set_user_sus(self, interaction: discord.Interaction, member: discord.Member, sus: int):
        user = self.sus_users[str(member.id)]

        user.append(sus)

        async with aiofiles.open(SUS_USERS, "wb", encoding="utf-8") as f:
            await f.write(msgspec.json.format(self.encoder.encode(self.sus_users), indent=2))

        await interaction.response.send_message(f"{member.mention} har nu fått nya demon-attributer.")

    @app_commands.command(name="coinflip", description="Singlar slant")
    async def coinflip(self, interaction: discord.Interaction):
        result = random.choice(["krona", "klave"])
        await interaction.response.send_message(f"Det blev **{result}**!")


async def setup(bot: commands.Bot):
    await bot.add_cog(Commands(bot))
