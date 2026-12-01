import discord
from discord import app_commands
from discord.ext import commands


@app_commands.default_permissions(administrator=True)
class Pride(commands.GroupCog, group_name="pride", group_description="🏳️‍🌈"):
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

    @app_commands.command(name="set_announcement_channel", description="Ändra announcement kanal")
    async def set_announcement_channel(self, interaction: discord.Interaction, announcement_channel: discord.TextChannel):
        if self.channel == announcement_channel.id:
            return await interaction.response.send_message(f"{announcement_channel} är redan vald", ephemeral=True)

        self.channel = announcement_channel.id

        await interaction.response.send_message(f"Ändrade annoucement kanal for pridereactions till {announcement_channel}", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(Pride(bot))
