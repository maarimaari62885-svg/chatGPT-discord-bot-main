import os
import asyncio
import discord
from discord import app_commands
from typing import Optional

from src.aclient import discordClient
from src.providers import ProviderType
from src import log, personas
from src.log import logger

def run_discord_bot():
    @discordClient.event
    async def on_ready():
        await discordClient.send_start_prompt()
        await discordClient.tree.sync()
        loop = asyncio.get_event_loop()
        loop.create_task(discordClient.process_messages())
        logger.info(f'{discordClient.user} is now running!')

    @discordClient.tree.command(name="chat", description="Have a chat with AI")
    async def chat(interaction: discord.Interaction, *, message: str):
        if len(message) > 2000:
            await interaction.response.send_message("❌ Message too long (max 2000 characters)", ephemeral=True)
            return
        
        message = message.strip()
        if not message:
            await interaction.response.send_message("❌ Please provide a message", ephemeral=True)
            return
        
        if discordClient.is_replying_all:
            await interaction.response.defer(ephemeral=False)
            await interaction.followup.send("> **WARN: You are already on replyAll mode. Use `/replyall` again to switch back.**")
            return

        if interaction.user == discordClient.user:
            return

        username = str(interaction.user)
        discordClient.current_channel = interaction.channel
        logger.info(f"{username} : /chat [{message}] in ({discordClient.current_channel})")
        await discordClient.enqueue_message(interaction, message)

    @discordClient.tree.command(name="provider", description="Switch AI provider and model")
    async def provider(interaction: discord.Interaction):
        class ProviderSelect(discord.ui.Select):
            def __init__(self):
                options = []
                available_providers = discordClient.provider_manager.get_available_providers()
                
                for provider_type in available_providers:
                    emoji_map = {
                        ProviderType.FREE: "🆓",
                        ProviderType.OPENAI: "🟢",
                        ProviderType.CLAUDE: "🟣",
                        ProviderType.GEMINI: "🔵",
                        ProviderType.GROK: "⚫"
                    }
                    options.append(discord.SelectOption(
                        label=provider_type.value.capitalize(),
                        value=provider_type.value,
                        emoji=emoji_map.get(provider_type, "🤖"),
                        default=(provider_type == discordClient.provider_manager.current_provider)
                    ))
                
                super().__init__(placeholder="Select a provider...", options=options)
            
            async def callback(self, interaction: discord.Interaction):
                selected_provider = ProviderType(self.values[0])
                provider = discordClient.provider_manager.get_provider(selected_provider)
                models = provider.get_available_models()

                if not models:
                    discordClient.switch_provider(selected_provider)
                    await interaction.response.send_message(f"✅ Switched to **{selected_provider.value}** provider", ephemeral=True)
                    return

                class ModelSelect(discord.ui.Select):
                    def __init__(self):
                        options = [discord.SelectOption(label="Auto (Best Available)", value="auto", emoji="🎯")]
                        for model in models[:24]:
                            emoji = "🖼️" if model.supports_image_generation else "💬"
                            options.append(discord.SelectOption(label=model.name, value=model.name, emoji=emoji))
                        super().__init__(placeholder="Select a model...", options=options)
                    
                    async def callback(self, interaction: discord.Interaction):
                        selected_model = self.values[0]
                        discordClient.switch_provider(selected_provider, selected_model)
                        await interaction.response.send_message(f"✅ Switched to **{selected_provider.value}** provider with **{selected_model}** model", ephemeral=True)
                
                model_view = discord.ui.View()
                model_view.add_item(ModelSelect())
                await interaction.response.send_message(f"Select a model for **{selected_provider.value}**:", view=model_view, ephemeral=True)
        
        provider_view = discord.ui.View()
        provider_view.add_item(ProviderSelect())

        info = discordClient.get_current_provider_info()
        embed = discord.Embed(
            title="🤖 AI Provider Settings",
            description=f"**Current Provider:** {info['provider']}\n**Current Model:** {info['current_model']}",
            color=discord.Color.blue()
        )
        await interaction.response.send_message(embed=embed, view=provider_view, ephemeral=True)

    @discordClient.tree.command(name="draw", description="Generate an image")
    async def draw(interaction: discord.Interaction, *, prompt: str):
        if len(prompt) > 500:
            await interaction.response.send_message("❌ Prompt too long (max 500 characters)", ephemeral=True)
            return
        prompt = prompt.strip()
        if not prompt:
            await interaction.response.send_message("❌ Please provide a prompt", ephemeral=True)
            return
        await interaction.response.defer()
        try:
            image_url = await discordClient.generate_image(prompt)
            embed = discord.Embed(title="🎨 Generated Image", description=f"**Prompt:** {prompt}", color=discord.Color.green())
            embed.set_image(url=image_url)
            await interaction.followup.send(embed=embed)
        except Exception as e:
            logger.error(f"Image generation error: {e}")
            await interaction.followup.send(f"❌ Failed to generate image: {str(e)}")

    # Run the bot
    token = os.getenv("DISCORD_BOT_TOKEN")
    if not token:
        logger.error("❌ Missing Discord Bot Token. Please check your .env file.")
        return
    
    discordClient.run(token)
