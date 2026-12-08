import json
import os
import re
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands

DATA_DIR = Path(__file__).parent.parent.parent / "data"
POLL_FILE = DATA_DIR / "poll.json"
SCRIPTS_FILE = DATA_DIR / "scripts.json"
SHEETS_DIR = DATA_DIR / "sheets"
MAX_IMAGES = 5


def load_json(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data: dict):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def get_empty_scripts_json() -> dict:
    return {"script_channel_id": None, "scripts": {}}


def make_script_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "script"


def make_script_autocomplete(in_poll: bool | None = None):
    async def autocomplete(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        scripts = load_json(SCRIPTS_FILE).get("scripts", {})
        query = current.lower()
        matches = [
            app_commands.Choice(name=data["name"], value=key)
            for key, data in sorted(scripts.items(), key=lambda item: item[1]["name"].lower())
            if (in_poll is None or bool(data.get("in_poll")) is in_poll)
            and query in data["name"].lower()
        ]
        return matches[:25]

    return autocomplete


class PollIOMixin:
    bot: commands.Bot

    def ensure_files(self):
        SHEETS_DIR.mkdir(parents=True, exist_ok=True)
        if not os.path.exists(SCRIPTS_FILE):
            save_json(SCRIPTS_FILE, get_empty_scripts_json())
        if not os.path.exists(POLL_FILE):
            save_json(POLL_FILE, {"poll_channel_id": None, "message_ids": []})


    def _build_script_files(self, script_data: dict) -> list[discord.File]:
        return [
            discord.File(path)
            for path in script_data.get("images", [])
            if os.path.exists(path)
        ]


    async def _save_attachments(self, script_key: str, attachments: list[discord.Attachment]) -> list[str]:
        saved_paths = []
        for idx, attachment in enumerate(attachments, start=1):
            ext = Path(attachment.filename).suffix or ".png"
            img_path = SHEETS_DIR / f"{script_key}_{idx}{ext}"
            await attachment.save(img_path)
            saved_paths.append(str(img_path))
        return saved_paths


    def _delete_script_images(self, script_data: dict):
        for img_path in script_data.get("images", []):
            if os.path.exists(img_path):
                os.remove(img_path)


    async def _validate_script_message(self, message: discord.Message):
        name = message.content.strip().split("\n")[0].strip()
        if not name or not message.attachments:
            await self._reject_message(message, "Vänligen bifoga character sheet **och** skriv namnet i samma meddelande.")
            return None
        if len(name) > 55:
            await self._reject_message(message, "För långt namn...")
            return None
        if len(message.attachments) > MAX_IMAGES:
            await self._reject_message(message, f"Max {MAX_IMAGES} bilder per script!")
            return None
        for att in message.attachments:
            if not att.content_type or not att.content_type.startswith("image/"):
                await self._reject_message(message, "Alla bifogade filer måste vara bilder (PNG, JPG, etc.).")
                return None
        return name, message.attachments


    async def _reject_message(self, message: discord.Message, reason: str):
        await message.add_reaction("❌")
        err = await message.reply(reason, mention_author=False)
        await err.delete(delay=8)


    async def _close_active_polls(self) -> bool:
        poll_json = load_json(POLL_FILE)
        channel_id = poll_json.get("poll_channel_id")
        message_ids = poll_json.get("message_ids", [])
        if not channel_id or not message_ids:
            return False

        closed_any = False
        try:
            poll_channel = self.bot.get_channel(channel_id) or await self.bot.fetch_channel(channel_id)
            if isinstance(poll_channel, discord.abc.Messageable):
                for message_id in message_ids:
                    try:
                        poll_message = await poll_channel.fetch_message(message_id)
                        if poll_message.poll and not poll_message.poll.is_finalised():
                            await poll_message.end_poll()
                            closed_any = True
                    except (discord.NotFound, discord.HTTPException):
                        continue
        except (discord.NotFound, discord.Forbidden):
            pass

        poll_json["message_ids"] = []
        save_json(POLL_FILE, poll_json)
        return closed_any


    async def _tally_poll_winners(
        self, poll_channel: discord.abc.Messageable, poll_ids: list[int]
    ) -> tuple[int, list[str]]:
        highest_votes = 0
        winners: list[str] = []

        for poll_id in poll_ids:
            try:
                poll_message = await poll_channel.fetch_message(poll_id)
            except discord.NotFound:
                continue
            if not poll_message.poll:
                continue

            for answer in poll_message.poll.answers:
                if answer.vote_count > highest_votes:
                    highest_votes = answer.vote_count
                    winners = [answer.text]
                elif answer.vote_count == highest_votes and highest_votes > 0:
                    winners.append(answer.text)

        return highest_votes, winners


    def _format_winners(self, winners: list[str]) -> str:
        if len(winners) == 2:
            return f"**{winners[0]}** och **{winners[1]}**"
        return ", ".join(f"**{w}**" for w in winners[:-1]) + f" och **{winners[-1]}**"


    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        scripts_json = load_json(SCRIPTS_FILE)
        if message.channel.id != scripts_json.get("script_channel_id"):
            return

        validated = await self._validate_script_message(message)
        if not validated:
            return
        script_name, attachments = validated

        script_key = make_script_key(script_name)
        if script_key in scripts_json["scripts"]:
            return await self._reject_message(message, f"Ett script med namnet **{script_name}** finns redan.")

        saved_paths = await self._save_attachments(script_key, attachments)
        scripts_json["scripts"][script_key] = {
            "name": script_name,
            "images": saved_paths,
            "in_poll": False,
            "message_id": message.id,
        }
        save_json(SCRIPTS_FILE, scripts_json)
        print(f"[POLL] Added script '{script_key}' because a valid message got uploaded.")
        await message.add_reaction("✅")


    @commands.Cog.listener()
    async def on_raw_message_edit(self, payload: discord.RawMessageUpdateEvent):
        if not self.bot.user:
            return
        scripts_json = load_json(SCRIPTS_FILE)
        if payload.channel_id != scripts_json.get("script_channel_id"):
            return

        channel = self.bot.get_channel(payload.channel_id) or await self.bot.fetch_channel(payload.channel_id)
        if not isinstance(channel, discord.abc.Messageable):
            return

        try:
            message = await channel.fetch_message(payload.message_id)
        except (discord.NotFound, discord.Forbidden):
            return

        if message.author.bot or not message.guild:
            return

        for reaction in message.reactions:
            if reaction.me and str(reaction.emoji) in ("✅", "❌"):
                try:
                    await message.remove_reaction(reaction.emoji, self.bot.user)
                except discord.HTTPException:
                    pass

        validated = await self._validate_script_message(message)
        if not validated:
            return
        new_name, attachments = validated

        scripts = scripts_json["scripts"]
        new_key = make_script_key(new_name)
        old_key = next((k for k, d in scripts.items() if d.get("message_id") == message.id), None)

        if new_key in scripts and new_key != old_key:
            return await self._reject_message(message, f"Ett annat script med namnet **{new_name}** finns redan.")

        in_poll = False
        if old_key:
            in_poll = scripts[old_key].get("in_poll", False)
            self._delete_script_images(scripts[old_key])
            del scripts[old_key]

        saved_paths = await self._save_attachments(new_key, attachments)
        scripts[new_key] = {
            "name": new_name,
            "images": saved_paths,
            "in_poll": in_poll,
            "message_id": message.id,
        }
        save_json(SCRIPTS_FILE, scripts_json)
        print(f"[POLL] Modified script '{new_key}' because its upload message was edited.")
        await message.add_reaction("✅")


    @commands.Cog.listener()
    async def on_raw_message_delete(self, payload: discord.RawMessageDeleteEvent):
        scripts_json = load_json(SCRIPTS_FILE)
        if payload.channel_id != scripts_json.get("script_channel_id"):
            return

        scripts = scripts_json["scripts"]
        script_to_remove = next((k for k, d in scripts.items() if d.get("message_id") == payload.message_id), None)

        if script_to_remove:
            self._delete_script_images(scripts[script_to_remove])
            del scripts[script_to_remove]
            save_json(SCRIPTS_FILE, scripts_json)
            print(f"[POLL] Deleted script '{script_to_remove}' because its upload message was deleted.")