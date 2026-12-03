import json
import os
import re
from datetime import timedelta
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands

DATA_DIR = Path(__file__).parent.parent.parent / "data"

POLL_FILE = DATA_DIR / "poll.json"
SCRIPTS_FILE = DATA_DIR / "scripts.json"
SHEETS_DIR = DATA_DIR / "sheets"


def load_json(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def save_json(path: Path, data: dict):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

def get_empty_scripts_json():
    return {
        "script_channel_id": None,
        "scripts": {}
    }

def make_script_key(name: str) -> str:
    safe_name = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return safe_name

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

@app_commands.default_permissions(administrator=True)
class WeeklyPoll(commands.GroupCog, group_name="botc", group_description="Admin-kommandon gällande botc poll/script hantering."):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.ensure_files()

    def ensure_files(self):
        SHEETS_DIR.mkdir(parents=True, exist_ok=True)

        if not os.path.exists(SCRIPTS_FILE): save_json(SCRIPTS_FILE, get_empty_scripts_json())

        if not os.path.exists(POLL_FILE):
            new_poll_json = {
                "poll_channel_id": None,
                "message_ids": []
            }
            save_json(POLL_FILE, new_poll_json)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return

        scripts_json = load_json(SCRIPTS_FILE)
        if message.channel.id != scripts_json["script_channel_id"]:
            return

        script_name = message.content.strip().split("\n")[0].strip()
        if not script_name or not message.attachments:
            await message.add_reaction("❌")
            err = await message.reply(
                "Vänligen bifoga character sheet **och** skriv namnet i samma meddelande",
                mention_author=False
            )
            await err.delete(delay=8)
            return
        
        if len(script_name) > 55:
            await message.add_reaction("❌")
            err = await message.reply(
                "För långt namn...",
                mention_author=False
            )
            await err.delete(delay=8)
            return

        attachment = message.attachments[0]
        if not attachment.content_type or not attachment.content_type.startswith("image/"):
            await message.add_reaction("❌")
            err = await message.reply("Bilden måste vara en bildfil (PNG, JPG, etc.).", mention_author=False)
            await err.delete(delay=8)
            return

        script_key = make_script_key(script_name)
        if script_key in scripts_json["scripts"]:
            await message.add_reaction("❌")
            err = await message.reply(
                f"Ett script med namnet **{script_name}** finns redan.",
                mention_author=False
            )
            await err.delete(delay=8)
            return

        ext = Path(attachment.filename).suffix or ".png"
        saved_image_path = SHEETS_DIR / f"{script_key}{ext}"
        await attachment.save(saved_image_path)

        scripts_json["scripts"][script_key] = {
            "name": script_name,
            "image": str(saved_image_path),
            "in_poll": False,
            "message_id": message.id
        }
        save_json(SCRIPTS_FILE, scripts_json)

        await message.add_reaction("✅")

    @commands.Cog.listener()
    async def on_raw_message_edit(self, payload: discord.RawMessageUpdateEvent):
        if not self.bot.user: return
        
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

        new_name = message.content.strip().split("\n")[0].strip()
        if not new_name or not message.attachments:
            await message.add_reaction("❌")
            err = await message.reply(
                "Vänligen behåll både character sheet **och** namnet i meddelandet.",
                mention_author=False
            )
            await err.delete(delay=8)
            return

        if len(new_name) > 55:
            await message.add_reaction("❌")
            err = await message.reply("För långt namn...", mention_author=False)
            await err.delete(delay=8)
            return

        attachment = message.attachments[0]
        if not attachment.content_type or not attachment.content_type.startswith("image/"):
            await message.add_reaction("❌")
            err = await message.reply("Bilden måste vara en bildfil (PNG, JPG, etc.).", mention_author=False)
            await err.delete(delay=8)
            return

        scripts = scripts_json["scripts"]
        new_key = make_script_key(new_name)

        old_key = next(
            (key for key, data in scripts.items() if data.get("message_id") == message.id),
            None
        )

        if new_key in scripts and new_key != old_key:
            await message.add_reaction("❌")
            err = await message.reply(
                f"Ett annat script med namnet **{new_name}** finns redan.",
                mention_author=False
            )
            await err.delete(delay=8)
            return

        in_poll = False
        if old_key:
            in_poll = scripts[old_key].get("in_poll", False)
            old_img = scripts[old_key].get("image")
            if old_img and os.path.exists(old_img):
                os.remove(old_img)
            del scripts[old_key]

        ext = Path(attachment.filename).suffix or ".png"
        saved_image_path = SHEETS_DIR / f"{new_key}{ext}"
        await attachment.save(saved_image_path)

        scripts[new_key] = {
            "name": new_name,
            "image": str(saved_image_path),
            "in_poll": in_poll,
            "message_id": message.id
        }
        save_json(SCRIPTS_FILE, scripts_json)

        await message.add_reaction("✅")

    @commands.Cog.listener()
    async def on_raw_message_delete(self, payload: discord.RawMessageDeleteEvent):
        scripts_json = load_json(SCRIPTS_FILE)
        if payload.channel_id != scripts_json["script_channel_id"]:
            return

        scripts = scripts_json["scripts"]
        script_to_remove = next(
            (key for key, data in scripts.items() if data.get("message_id") == payload.message_id),
            None
        )

        if script_to_remove:
            img_path = scripts[script_to_remove].get("image")
            if img_path and os.path.exists(img_path):
                os.remove(img_path)
          
            del scripts[script_to_remove]
            save_json(SCRIPTS_FILE, scripts_json)
            print(f"[BOTC] Deleted script '{script_to_remove}' because its upload message was deleted.")

    @app_commands.command(name="set_script_channel", description="Ändra script kanal **rensar script databas**")
    async def set_script_channel(self, interaction: discord.Interaction, script_channel: discord.TextChannel):

        script_json = load_json(SCRIPTS_FILE)

        if script_json["script_channel_id"] == script_channel.id:
            return await interaction.response.send_message(f"{script_channel} är redan valt", ephemeral=True)

        script_json = get_empty_scripts_json()
        script_json["script_channel_id"] = script_channel.id
        save_json(SCRIPTS_FILE, script_json)

        if SHEETS_DIR.exists():
            for item in SHEETS_DIR.iterdir():
                item.unlink()

        await interaction.response.send_message(f"Ändrade scripts_kanalen till {script_channel} (eventuella scripts i gamla kanalen är bortagna)", ephemeral=True)

    @app_commands.command(name="saved_scripts", description="Visa sparade script")
    async def saved_scripts(self, interaction: discord.Interaction):
        scripts_json = load_json(SCRIPTS_FILE)

        if not scripts_json["scripts"]:
            return await interaction.response.send_message("Inga scripts sparade", ephemeral=True)

        lines = []
        for key, script_data in scripts_json["scripts"].items():
            lines.append(f" - **{script_data['name']}**{' 🏳️‍⚧️' if script_data['in_poll'] else ''}: {key}")

        await interaction.response.send_message("\n".join(lines), ephemeral=True)

    @app_commands.command(name="display_script", description="Visa sparat script")
    @app_commands.autocomplete(script_key=make_script_autocomplete())
    async def display_script(self, interaction: discord.Interaction, script_key: str, channel: discord.TextChannel):
        scripts_json = load_json(SCRIPTS_FILE)
        script = scripts_json.get("scripts", {}).get(script_key)

        if not script:
            return await interaction.response.send_message("Scriptet finns inte.", ephemeral=True)

        img_path = script.get("image")
        if img_path and os.path.exists(img_path):
            await channel.send(content=(f"**{script['name']}**"), file=discord.File(img_path))
        else:
            return await interaction.response.send_message("Hittade inte bilden", ephemeral=True)

        await interaction.response.send_message(f"Skickat i {channel}", ephemeral=True)

    async def _set_script_poll_status(self, interaction: discord.Interaction, script_key: str, in_poll: bool):
        scripts_json = load_json(SCRIPTS_FILE)
        scripts = scripts_json.get("scripts", {})
        script = scripts.get(script_key)

        if not script:
            return await interaction.response.send_message("Scriptet finns inte.", ephemeral=True)

        if script.get("in_poll") == in_poll:
            msg = "Redan tillagt" if in_poll else "Redan borttaget"
            return await interaction.response.send_message(msg, ephemeral=True)

        script_channel_id = scripts_json.get("script_channel_id")
        if not script_channel_id:
            return await interaction.response.send_message("Ingen script-kanal är inställd.", ephemeral=True)

        script_channel = self.bot.get_channel(script_channel_id) or await self.bot.fetch_channel(script_channel_id)

        if isinstance(script_channel, discord.abc.Messageable):
            script_message = await script_channel.fetch_message(script["message_id"])

            if in_poll:
                await script_message.add_reaction("🗳️")
                status_text = "tillagt"
            else:
                if self.bot.user is not None:
                    await script_message.remove_reaction("🗳️", self.bot.user)
                status_text = "borttaget"

            script["in_poll"] = in_poll
            save_json(SCRIPTS_FILE, scripts_json)
            return await interaction.response.send_message(
                f"{script['name']} är nu {status_text}.",
                ephemeral=True
            )

        return await interaction.response.send_message("Något gick fel.", ephemeral=True)

    @app_commands.command(name="add_script", description="Addera script till poll")
    @app_commands.autocomplete(script=make_script_autocomplete(in_poll=False))
    async def add_script(self, interaction: discord.Interaction, script: str):
        await self._set_script_poll_status(interaction, script, in_poll=True)

    @app_commands.command(name="remove_script", description="Ta bort script från poll")
    @app_commands.autocomplete(script=make_script_autocomplete(in_poll=True))
    async def remove_script(self, interaction: discord.Interaction, script: str):
        await self._set_script_poll_status(interaction, script, in_poll=False)
    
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

    @app_commands.command(name="poll", description="Skicka poll och lägg upp scripts i en tråd")
    async def poll(self, interaction: discord.Interaction, channel: discord.TextChannel, message: str):
        await interaction.response.defer(ephemeral=True)

        scripts_json = load_json(SCRIPTS_FILE)
        scripts = scripts_json.get("scripts", {})

        active_scripts = sorted(
            [script_data for script_data in scripts.values() if script_data.get("in_poll")],
            key=lambda d: d["name"].lower()
        )

        if not active_scripts:
            return await interaction.followup.send(
                "Det finns inga scripts tillagda i pollen! Använd `/botc add_script` först.",
                ephemeral=True
            )

        await self._close_active_polls()

        poll_duration = timedelta(weeks=2)
        chunks = [active_scripts[i:i + 10] for i in range(0, len(active_scripts), 10)]
        total_polls = len(chunks)

        poll_messages = []

        for index, chunk in enumerate(chunks, start=1):
            title = f"Vilka scripts? ({index}/{total_polls})" if total_polls > 1 else "Vilka scripts?"

            poll = discord.Poll(
                question=title,
                duration=poll_duration,
                multiple=True
            )
            for script_data in chunk:
                poll.add_answer(text=script_data["name"])

            content = message if index == 1 else None
            msg = await channel.send(content=content, poll=poll)
            poll_messages.append(msg)

        thread = await poll_messages[-1].create_thread(
            name="Character Sheets",
        )

        for script_data in active_scripts:
            name = script_data["name"]
            img_path = script_data.get("image")

            if img_path and os.path.exists(img_path):
                await thread.send(
                    content=f"**{name}**",
                    file=discord.File(img_path)
                )
            else:
                await thread.send(content=f"**{name}** *(ingen bild hittades)*")

        await thread.edit(locked=True)

        poll_json = load_json(POLL_FILE)
        poll_json["poll_channel_id"] = channel.id
        poll_json["message_ids"] = [m.id for m in poll_messages]
        save_json(POLL_FILE, poll_json)

        await interaction.followup.send(
            f"Skickade poll och lade upp alla character sheets i tråden {thread.mention}!",
            ephemeral=True
        )

    @app_commands.command(name="close", description="Stäng pollen")
    async def close(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        poll_json = load_json(POLL_FILE)
        if not poll_json.get("poll_channel_id") or not poll_json.get("message_ids"):
            return await interaction.followup.send("Finns ingen aktiv poll att stänga.", ephemeral=True)

        closed = await self._close_active_polls()
        if closed:
            return await interaction.followup.send("Pollen stängdes.", ephemeral=True)
        return await interaction.followup.send("Pollen var redan stängd eller raderad.", ephemeral=True)

    @app_commands.command(name="winner", description="Annoncera script efter pollen")
    async def winner(self, interaction: discord.Interaction, channel: discord.TextChannel):
        await interaction.response.defer(ephemeral=True)

        poll_json = load_json(POLL_FILE)
        channel_id = poll_json.get("poll_channel_id")
        poll_ids = poll_json.get("message_ids", [])

        if not channel_id or not poll_ids:
            return await interaction.followup.send("Hittade ingen aktiv poll att räkna röster från.", ephemeral=True)

        try:
            poll_channel = self.bot.get_channel(channel_id) or await self.bot.fetch_channel(channel_id)
        except (discord.NotFound, discord.Forbidden):
            return await interaction.followup.send("Kunde inte hitta kanalen där pollen skickades.", ephemeral=True)

        if not isinstance(poll_channel, discord.abc.Messageable):
            return await interaction.followup.send("Hittade ingen aktiv poll att räkna röster från.", ephemeral=True)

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

        if not winners:
            return await interaction.followup.send("Ingen röstade på något script den här veckan!", ephemeral=True)

        if len(winners) == 1:
            winner_name = winners[0]
            scripts = load_json(SCRIPTS_FILE).get("scripts", {})

            script_data = (
                scripts.get(make_script_key(winner_name))
                or next((data for data in scripts.values() if data["name"] == winner_name), None)
            )

            if not script_data:
                return await interaction.followup.send(f"Vinnande scriptet, **{winner_name}**, hittades inte längre.", ephemeral=True)

            image_path = script_data.get("image")
            text = f"Veckans vinnande script med **{highest_votes}** röst{'er' if highest_votes > 1 else ''} är: **{winner_name}**!"

            if image_path and os.path.exists(image_path):
                await channel.send(content=text, file=discord.File(image_path))
            else:
                await channel.send(content=text)
        else:
            if len(winners) == 2:
                formatted = f"**{winners[0]}** och **{winners[1]}**"
            else:
                formatted = ", ".join(f"**{w}**" for w in winners[:-1]) + f" och **{winners[-1]}**"

            await channel.send(
                f"Oavgjort med **{highest_votes}** röst{'er' if highest_votes > 1 else ''} mellan {formatted}!"
            )

        await self._close_active_polls()
        await interaction.followup.send("Vinnaren har annonserats!", ephemeral=True)

async def setup(bot: commands.Bot):
    await bot.add_cog(WeeklyPoll(bot))
