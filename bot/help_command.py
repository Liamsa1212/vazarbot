"""Custom embed-based !help command for VazarBot."""

from __future__ import annotations

import difflib
from typing import Mapping

import discord
from discord.ext import commands

from util import COLOR_ERROR, COLOR_INFO, error_embed


class VazarHelpCommand(commands.HelpCommand):
    """Rich embed help command tailored for prefix commands."""

    def __init__(self) -> None:
        super().__init__(
            command_attrs={
                "help": "Show all commands or detailed usage for a specific command.",
                "aliases": ["h", "commands"],
            }
        )

    def _prefix(self) -> str:
        return self.context.clean_prefix if self.context else "!"

    def _signature(self, command: commands.Command) -> str:
        prefix = self._prefix()
        usage = command.usage or command.signature
        return f"{prefix}{command.qualified_name} {usage}".strip()

    async def send_bot_help(
        self,
        mapping: Mapping[commands.Cog | None, list[commands.Command]],
    ) -> None:
        prefix = self._prefix()
        embed = discord.Embed(
            title="📖 VazarBot Command Guide",
            description=(
                f"Use `{prefix}help <command>` for examples and syntax.\n"
                f"Current prefix: `{prefix}`"
            ),
            color=COLOR_INFO,
        )

        for cog, cog_commands in mapping.items():
            filtered = await self.filter_commands(cog_commands, sort=True)
            if not filtered:
                continue

            category = cog.qualified_name if cog else "General"
            lines = []
            for cmd in filtered:
                summary = cmd.short_doc or "No description"
                lines.append(f"• `{self._signature(cmd)}` — {summary}")

            embed.add_field(
                name=category,
                value="\n".join(lines),
                inline=False,
            )

        embed.set_footer(text=f"Tip: Multi-word titles don't need quotes! Try {prefix}notify in 10m Standup meeting")
        await self.get_destination().send(embed=embed)

    async def send_cog_help(self, cog: commands.Cog) -> None:
        prefix = self._prefix()
        filtered = await self.filter_commands(cog.get_commands(), sort=True)
        embed = discord.Embed(
            title=f"📂 {cog.qualified_name} Commands",
            description=cog.description or "",
            color=COLOR_INFO,
        )

        if not filtered:
            embed.description = "No commands available in this category."
        else:
            for cmd in filtered:
                embed.add_field(
                    name=f"`{self._signature(cmd)}`",
                    value=cmd.help or cmd.short_doc or "No description",
                    inline=False,
                )

        embed.set_footer(text=f"Use {prefix}help <command> for examples")
        await self.get_destination().send(embed=embed)

    async def send_command_help(self, command: commands.Command) -> None:
        prefix = self._prefix()
        embed = discord.Embed(
            title=f"Command: `{prefix}{command.qualified_name}`",
            description=command.help or command.description or "No description provided.",
            color=COLOR_INFO,
        )
        embed.add_field(
            name="Usage",
            value=f"```{self._signature(command)}```",
            inline=False,
        )

        if command.aliases:
            aliases_text = ", ".join(f"`{prefix}{alias}`" for alias in command.aliases)
            embed.add_field(name="Aliases", value=aliases_text, inline=False)

        examples = command.extras.get("examples")
        if examples:
            rendered = "\n".join(ex.format(p=prefix) for ex in examples)
            embed.add_field(name="Examples", value=f"```{rendered}```", inline=False)

        await self.get_destination().send(embed=embed)

    async def command_not_found(self, string: str) -> str:
        prefix = self._prefix()
        all_names = [cmd.name for cmd in self.context.bot.commands if not cmd.hidden]
        all_names.extend(
            alias
            for cmd in self.context.bot.commands
            if not cmd.hidden
            for alias in cmd.aliases
        )
        matches = difflib.get_close_matches(string.lower(), all_names, n=3, cutoff=0.5)
        if matches:
            suggestion = ", ".join(f"`{prefix}{m}`" for m in matches)
            return f"Command `{prefix}{string}` not found. Did you mean: {suggestion}?"
        return f"Command `{prefix}{string}` not found. Run `{prefix}help` to see all commands."

    async def send_error_message(self, error: str) -> None:
        embed = error_embed("Help Lookup Failed", error)
        embed.color = COLOR_ERROR
        await self.get_destination().send(embed=embed)
