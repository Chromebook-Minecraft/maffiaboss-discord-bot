import asyncio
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
    with open(path, "rb") as f:
        return decoder.decode(f.read())


async def save_json(encoder: msgspec.json.Encoder, path: Path, data: dict):
    async with aiofiles.open(path, "wb") as f:
        await f.write(msgspec.json.format(encoder.encode(data), indent=2))


class SusMeter(commands.Cog):
    def ensure_files(self):
        CONSTANT_DIR.mkdir(parents=True, exist_ok=True)
        if not os.path.exists(path=SUS_USERS):
            print("[SUS-METER] No sus-o-meter users found.")
            asyncio.run(save_json(self.encoder, SUS_USERS, {}))
        if not os.path.exists(path=SUS_RANGES):
            print("[SUS-METER] No sus-o-meter ranges found.")
            asyncio.run(save_json(self.encoder, SUS_RANGES, {}))
        self.sus_users = defaultdict(list, load_json(self.decoder, SUS_USERS))
        self.sus_ranges = list(load_json(self.decoder, SUS_RANGES).values())


    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.encoder = msgspec.json.Encoder()
        self.decoder = msgspec.json.Decoder()
        self.ensure_files()


    @app_commands.command(name="sus-o-meter", description="Kollar hur stor chans det är att någon är Demonen")
    async def sus(self, interaction: discord.Interaction, member: discord.User):
        if not self.bot.user:
            return await interaction.response.send_message("Något gick fel", ephemeral=True)

        if member.id == self.bot.user.id:
            return await interaction.response.send_message(f"{member.mention} är **100% Townsfolk** — Vad trodde du ens?", allowed_mentions=AllowedMentions.none())

        sus_alternatives = self.sus_users.get(str(member.id), None)

        percent = random.choice(sus_alternatives) if sus_alternatives else random.Random(member.id+datetime.date.today().day).randint(40, 95)

        verdict = "???"
        for sus_range in self.sus_ranges:
            if sus_range["lower"] <= percent <= sus_range["upper"]:
                verdict = sus_range["verdict"]

        await interaction.response.send_message(f"{member.mention} är **{percent}% Demon** — {verdict}", allowed_mentions=AllowedMentions.none())


    @app_commands.command(name="sus-o-rigg", description="Ange hur mycket demon någon är")
    @app_commands.default_permissions(administrator=True)
    async def set_user_sus(self, interaction: discord.Interaction, member: discord.User, sus: app_commands.Range[int, 0, 999] | None = None):
        
        if sus is not None:
            self.sus_users[str(member.id)].append(sus)
        else:
            self.sus_users.pop(str(member.id), None)

        await save_json(self.encoder, SUS_USERS, self.sus_users)

        await interaction.response.send_message(f"{member.mention} har nu fått nya demon-attributer.")


async def setup(bot: commands.Bot):
    await bot.add_cog(SusMeter(bot))
