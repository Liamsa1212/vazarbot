"""Consistent Discord embed builders for VazarBot."""

from __future__ import annotations

import discord

COLOR_SUCCESS = discord.Color.from_rgb(34, 197, 94)
COLOR_ERROR = discord.Color.from_rgb(239, 68, 68)
COLOR_WARNING = discord.Color.from_rgb(245, 158, 11)
COLOR_INFO = discord.Color.from_rgb(59, 130, 246)


def make_embed(
    title: str,
    description: str = "",
    color: discord.Color = COLOR_INFO,
    footer: str | None = None,
) -> discord.Embed:
    """Create a styled Discord embed."""
    embed = discord.Embed(title=title, description=description, color=color)
    if footer:
        embed.set_footer(text=footer)
    return embed


def success_embed(title: str, description: str = "", footer: str | None = None) -> discord.Embed:
    return make_embed(f"✅ {title}", description, COLOR_SUCCESS, footer)


def error_embed(title: str, description: str = "", footer: str | None = None) -> discord.Embed:
    return make_embed(f"❌ {title}", description, COLOR_ERROR, footer)


def warning_embed(title: str, description: str = "", footer: str | None = None) -> discord.Embed:
    return make_embed(f"⚠️ {title}", description, COLOR_WARNING, footer)


def info_embed(title: str, description: str = "", footer: str | None = None) -> discord.Embed:
    return make_embed(title, description, COLOR_INFO, footer)
