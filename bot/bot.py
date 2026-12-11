"""Core Discord bot subclass, extension loading, and global error handling."""

from __future__ import annotations

import difflib

from discord.ext import commands
from loguru import logger

from util import ApiError, GoogleCalendarService, VazarApiClient, error_embed
from .bot_config import INTENTS, BotConfig, bot_config, get_prefix
from .help_command import VazarHelpCommand

EXTENSIONS = (
    "cogs.notifications",
    "cogs.appointments",
    "cogs.popup",
    "cogs.settings",
)


class VazarBot(commands.Bot):
    """VazarBot Discord client with injected config, API client, and error embeds."""

    def __init__(
        self,
        config: BotConfig | None = None,
        api_client: VazarApiClient | None = None,
        calendar_service: GoogleCalendarService | None = None,
    ) -> None:
        self.config = config or bot_config
        self.api_client = api_client or VazarApiClient(config=self.config)
        self.calendar_service = calendar_service or GoogleCalendarService(config=self.config)
        super().__init__(
            command_prefix=get_prefix,
            intents=INTENTS,
            help_command=VazarHelpCommand(),
            case_insensitive=True,
        )

    async def setup_hook(self) -> None:
        for ext in EXTENSIONS:
            await self.load_extension(ext)
            logger.info(f"Loaded extension: {ext}")

    async def close(self) -> None:
        await self.api_client.close()
        await super().close()

    async def on_ready(self) -> None:
        logger.info(f"Bot ready as {self.user} (prefix='{self.config.prefix}', api='{self.config.api_url}')")

    async def on_command_error(self, ctx: commands.Context, error: commands.CommandError) -> None:
        if hasattr(ctx.command, "on_error"):
            return

        original = getattr(error, "original", error)
        prefix = ctx.clean_prefix

        if isinstance(error, commands.CommandNotFound):
            if not self.config.reply_unknown_command:
                return
            invoked = ctx.invoked_with or ""
            names = [c.name for c in self.commands if not c.hidden]
            matches = difflib.get_close_matches(invoked.lower(), names, n=2, cutoff=0.55)
            hint = (
                "Did you mean: " + ", ".join(f"`{prefix}{m}`" for m in matches)
                if matches
                else f"Type `{prefix}help` to list all commands."
            )
            await ctx.send(embed=error_embed(f"Unknown command `{prefix}{invoked}`", hint))
            return

        if isinstance(error, (commands.MissingRequiredArgument, commands.BadArgument, commands.UserInputError)):
            usage = f"{prefix}{ctx.command.qualified_name} {ctx.command.usage or ctx.command.signature}".strip()
            await ctx.send(
                embed=error_embed(
                    "Invalid Command Usage",
                    f"{error}\n\n**Usage:** `{usage}`\nRun `{prefix}help {ctx.command.qualified_name}` for examples.",
                )
            )
            return

        if isinstance(error, commands.MissingPermissions):
            await ctx.send(
                embed=error_embed("Permission Denied", "You need administrator permissions for this command.")
            )
            return

        if isinstance(error, commands.CheckFailure):
            await ctx.send(embed=error_embed("Command Blocked", str(error)))
            return

        if isinstance(original, ApiError):
            await ctx.send(embed=error_embed("VazarApp Error", str(original)))
            return

        logger.exception("Unhandled command error", exc_info=original)
        await ctx.send(embed=error_embed("Unexpected Error", str(original)))


bot = VazarBot()
