from datetime import timedelta

import discord
from discord import app_commands
from discord.ext import commands

from ._poll_io import (
    POLL_FILE,
    SCRIPTS_FILE,
    SHEETS_DIR,
    PollIOMixin,
    get_empty_scripts_json,
    load_json,
    make_script_autocomplete,
    make_script_key,
    save_json,
)


@app_commands.default_permissions(administrator=True)
class WeeklyPoll(PollIOMixin, commands.GroupCog, group_name="script", group_description="Admin-kommandon gällande botc poll/script hantering."):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.ensure_files()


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


    @app_commands.command(name="saved", description="Visa sparade script")
    async def saved_scripts(self, interaction: discord.Interaction):
        scripts = load_json(SCRIPTS_FILE).get("scripts", {})
        if not scripts:
            return await interaction.response.send_message("Inga scripts sparade", ephemeral=True)

        lines = [
            f" - **{data['name']}** ({len(data.get('images', []))} bild{'er' if len(data.get('images', [])) != 1 else ''}){' 🏳️‍⚧️' if data['in_poll'] else ''}"
            for key, data in scripts.items()
        ]
        await interaction.response.send_message("\n".join(lines), ephemeral=True)


    @app_commands.command(name="show", description="Visa sparat script")
    @app_commands.autocomplete(script=make_script_autocomplete())
    async def show_script(self, interaction: discord.Interaction, script: str):
        await interaction.response.defer()
        
        scripts_json = load_json(SCRIPTS_FILE)
        script_data = scripts_json.get("scripts", {}).get(script)
        if not script_data:
            return await interaction.followup.send("Scriptet finns inte.", ephemeral=True)

        files = self._build_script_files(script_data)
        if not files:
            return await interaction.followup.send("Hittade inga bilder för scriptet.", ephemeral=True)

        await interaction.followup.send(content=f"**{script_data['name']}**", files=files)


    async def _set_script_poll_status(self, interaction: discord.Interaction, script_key: str, in_poll: bool, multiple: bool = False):
        scripts_json = load_json(SCRIPTS_FILE)
        scripts = scripts_json.get("scripts", {})
        script = scripts.get(script_key)
        if not script:
            if not multiple:
                return await interaction.response.send_message("Scriptet finns inte.", ephemeral=True)
            else:
                return await interaction.followup.send(f"{script_key} hittades inte, hoppar över.", ephemeral=True)

        if script.get("in_poll") == in_poll:
            msg = "Redan tillagt" if in_poll else "Redan borttaget"
            if not multiple:
                return await interaction.response.send_message(msg, ephemeral=True)
            else:
                return

        script_channel_id = scripts_json.get("script_channel_id")
        if not script_channel_id:
            if not multiple:
                return await interaction.response.send_message("Ingen script-kanal är inställd.", ephemeral=True)
            else:
                return

        script_channel = self.bot.get_channel(script_channel_id) or await self.bot.fetch_channel(script_channel_id)
        if isinstance(script_channel, discord.abc.Messageable):
            script_message = await script_channel.fetch_message(script["message_id"])

            emoji = interaction.client.get_emoji(1508249143288791130) or "🏳️‍⚧️"
            if in_poll:
                await script_message.add_reaction(emoji)
                status_text = "tillagt"
            else:
                if self.bot.user is not None:
                    await script_message.remove_reaction(emoji, self.bot.user)
                status_text = "borttaget"

            script["in_poll"] = in_poll
            save_json(SCRIPTS_FILE, scripts_json)
            if not multiple:
                return await interaction.response.send_message(f"{script['name']} är nu {status_text}.", ephemeral=True)
            else:
                return

        if not multiple:
            return await interaction.response.send_message("Något gick fel.", ephemeral=True)
        else:
            return


    async def _set_all_script_statuses(self, interaction: discord.Interaction, in_poll: bool):
        await interaction.response.defer(ephemeral=True)

        scripts_json = load_json(SCRIPTS_FILE)
        scripts = scripts_json.get("scripts", {})

        for script_name in scripts:
            await self._set_script_poll_status(interaction, script_key=script_name, in_poll=in_poll, multiple=True)

        await interaction.followup.send(f"{'Lade till' if in_poll else 'Tog bort'} alla scripts {'från' if not in_poll else 'till'} pollen.")


    @app_commands.command(name="add", description="Addera script till poll")
    @app_commands.autocomplete(script=make_script_autocomplete(in_poll=False))
    async def add_script(self, interaction: discord.Interaction, script: str):
        await self._set_script_poll_status(interaction, script_key=script, in_poll=True)


    @app_commands.command(name="add_all", description="Lägg till alla script i pollen.")
    async def add_all_scripts(self, interaction: discord.Interaction):
        await self._set_all_script_statuses(interaction=interaction, in_poll=True)


    @app_commands.command(name="remove", description="Ta bort script från poll")
    @app_commands.autocomplete(script=make_script_autocomplete(in_poll=True))
    async def remove_script(self, interaction: discord.Interaction, script: str):
        await self._set_script_poll_status(interaction, script_key=script, in_poll=False)


    @app_commands.command(name="remove_all", description="Ta bort alla script i pollen.")
    async def remove_all_scripts(self, interaction: discord.Interaction):
        await self._set_all_script_statuses(interaction=interaction, in_poll=False)


    @app_commands.command(name="poll", description="Skicka poll och lägg upp scripts i en tråd")
    async def poll(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        channel = interaction.channel
        if not isinstance(channel, discord.abc.Messageable):
            return await interaction.followup.send("Något gick fel", ephemeral=True)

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

        chunks = [active_scripts[i : i + 10] for i in range(0, len(active_scripts), 10)]
        poll_messages = []

        for index, chunk in enumerate(chunks, start=1):
            title = f"Vilka scripts? ({index}/{len(chunks)})" if len(chunks) > 1 else "Vilka scripts?"
            poll = discord.Poll(question=title, duration=timedelta(weeks=2), multiple=True)
            for script_data in chunk:
                poll.add_answer(text=script_data["name"])

            msg = await channel.send(content=None, poll=poll)
            poll_messages.append(msg)

        thread = await poll_messages[-1].create_thread(name="Character Sheets")
        for script_data in active_scripts:
            files = self._build_script_files(script_data)
            if files:
                await thread.send(content=f"**{script_data['name']}**", files=files)
            else:
                await thread.send(content=f"**{script_data['name']}** *(ingen bild hittades)*")

        await thread.edit(locked=True)

        poll_json = load_json(POLL_FILE)
        poll_json["poll_channel_id"] = channel.id
        poll_json["message_ids"] = [m.id for m in poll_messages]
        save_json(POLL_FILE, data=poll_json)

        await interaction.followup.send("Skickade poll.", ephemeral=True)


    @app_commands.command(name="close", description="Stäng pollen")
    async def close(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        poll_json = load_json(POLL_FILE)
        if not poll_json.get("poll_channel_id") or not poll_json.get("message_ids"):
            return await interaction.followup.send("Finns ingen aktiv poll att stänga.", ephemeral=True)

        closed = await self._close_active_polls()
        if closed: return await interaction.followup.send("Pollen stängdes.", ephemeral=True)
        return await interaction.followup.send("Pollen var redan stängd eller raderad.", ephemeral=True)


    @app_commands.command(name="winner", description="Annoncera script efter pollen")
    async def winner(self, interaction: discord.Interaction):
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

        highest_votes, winners = await self._tally_poll_winners(poll_channel, poll_ids)
        if not winners:
            return await interaction.followup.send("Ingen röstade på något script den här veckan!", ephemeral=True)

        vote_word = "röst" if highest_votes == 1 else "röster"
        if len(winners) == 1:
            winner_name = winners[0]
            scripts = load_json(SCRIPTS_FILE).get("scripts", {})
            script_data = scripts.get(make_script_key(winner_name)) or next(
                (data for data in scripts.values() if data["name"] == winner_name), None
            )
            if not script_data:
                return await interaction.followup.send(
                    f"Vinnande scriptet, **{winner_name}**, hittades inte längre.", ephemeral=True
                )

            files = self._build_script_files(script_data)
            text = f"Vinnande scriptet med **{highest_votes}** {vote_word} är: **{winner_name}**!"
            await poll_channel.send(content=text, files=files) if files else await poll_channel.send(content=text)
        else:
            await poll_channel.send(
                f"Oavgjort med **{highest_votes}** {vote_word} mellan {self._format_winners(winners)}!"
            )

        await self._close_active_polls()
        await interaction.followup.send("Vinnaren har annonserats!", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(WeeklyPoll(bot))
