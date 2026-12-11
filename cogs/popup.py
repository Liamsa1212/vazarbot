"""Instant popup alerts and live desktop countdown timer commands."""

from __future__ import annotations

from datetime import datetime

from discord.ext import commands
from loguru import logger

from util import (
    ApiError,
    discord_timestamp,
    error_embed,
    extract_duration_prefix,
    format_duration,
    info_embed,
    success_embed,
)

SEVERITIES = {"info", "warning", "urgent"}


def parse_popup_args(raw_text: str) -> tuple[str, str]:
    """Extract optional leading severity ('info'|'warning'|'urgent') and message."""
    stripped = raw_text.strip()
    if not stripped:
        raise ValueError("Popup message cannot be empty.")
    parts = stripped.split(maxsplit=1)
    if len(parts) == 2 and parts[0].lower() in SEVERITIES:
        return parts[0].lower(), parts[1].strip()
    return "urgent", stripped


class Alerts(commands.Cog, name="Alerts"):
    """Trigger immediate desktop popups and live countdown timers."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @property
    def _api(self):
        return self.bot.api_client

    @commands.command(
        name="popup",
        aliases=["alert", "pop"],
        usage="[info|warning|urgent] <message>",
        help="Display an immediate alert popup on the desktop. Multi-word messages don't need quotes.",
        extras={
            "examples": [
                "{p}popup Server restart in 2 minutes!",
                "{p}popup warning Take a stretch break",
                "{p}popup info Build finished successfully",
            ]
        },
    )
    async def popup(self, ctx: commands.Context, *, message: str) -> None:
        try:
            severity, text = parse_popup_args(message)
        except ValueError as exc:
            await ctx.send(embed=error_embed("Invalid Popup Message", str(exc)))
            return

        logger.info(f"{ctx.author} triggered {severity} popup: {text}")
        try:
            await self._api.popup(msg=text, severity=severity)
        except ApiError as exc:
            await ctx.send(embed=error_embed("Popup Failed", str(exc)))
            return

        await ctx.send(
            embed=success_embed(
                "Popup Dispatched",
                f"**Severity:** `{severity}`\n**Message:** {text}",
            )
        )

    @commands.command(
        name="timer",
        aliases=["countdown", "t"],
        usage="<duration> [title]",
        help="Start a live always-on-top desktop countdown timer window.",
        extras={
            "examples": [
                "{p}timer 25m Pomodoro focus",
                "{p}timer 1h 30m Deep work session",
                "{p}timer 10 minutes Tea is ready",
                "{p}timer 45s",
            ]
        },
    )
    async def timer(self, ctx: commands.Context, *, duration_and_title: str) -> None:
        try:
            seconds, title = extract_duration_prefix(duration_and_title)
        except ValueError as exc:
            await ctx.send(embed=error_embed("Invalid Timer Duration", str(exc)))
            return

        clean_title = title or "Timer"
        try:
            res = await self._api.start_timer(title=clean_title, duration_seconds=seconds)
        except ApiError as exc:
            await ctx.send(embed=error_embed("Timer Failed", str(exc)))
            return

        timer_id = res.get("timer_id", "unknown")
        ends_line = ""
        if ends_raw := res.get("ends_at"):
            try:
                ends_line = f"\n🏁 Ends: {discord_timestamp(datetime.fromisoformat(ends_raw))}"
            except Exception:
                pass

        await ctx.send(
            embed=success_embed(
                "Timer Started",
                f"**{clean_title}** — `{format_duration(seconds)}`"
                f"{ends_line}\n🆔 Timer ID: `{timer_id}`",
                footer=f"Stop remotely with {ctx.clean_prefix}stoptimer {timer_id}",
            )
        )

    @commands.command(
        name="timers",
        aliases=["activetimers"],
        usage="",
        help="List all currently open desktop countdown timers.",
        extras={
            "examples": [
                "{p}timers",
            ]
        },
    )
    async def list_timers(self, ctx: commands.Context) -> None:
        try:
            timers = await self._api.list_timers()
        except ApiError as exc:
            await ctx.send(embed=error_embed("Failed to Fetch Timers", str(exc)))
            return

        if not timers:
            await ctx.send(
                embed=info_embed(
                    "⏱️ Active Timers",
                    f"No timers currently open. Start one with `{ctx.clean_prefix}timer 25m Focus`.",
                )
            )
            return

        lines = []
        for idx, item in enumerate(timers, start=1):
            tid = item.get("timer_id", "?")
            title = item.get("title", "Timer")
            ends_raw = item.get("ends_at", "")
            try:
                when_str = discord_timestamp(datetime.fromisoformat(ends_raw))
            except Exception:
                when_str = f"`{ends_raw}`"
            lines.append(f"**{idx}.** `{tid}` — **{title}**\n   🏁 {when_str}")

        await ctx.send(
            embed=info_embed(
                "⏱️ Active Timers",
                "\n".join(lines),
                footer=f"Stop a timer with {ctx.clean_prefix}stoptimer <timer_id>",
            )
        )

    @commands.command(
        name="stoptimer",
        aliases=["canceltimer", "closetimer"],
        usage="<timer_id>",
        help="Close an active desktop countdown timer by its ID.",
        extras={
            "examples": [
                "{p}stoptimer a1b2c3d4",
            ]
        },
    )
    async def stop_timer(self, ctx: commands.Context, timer_id: str) -> None:
        try:
            await self._api.stop_timer(timer_id)
        except ApiError as exc:
            await ctx.send(embed=error_embed("Stop Timer Failed", str(exc)))
            return

        await ctx.send(
            embed=success_embed("Timer Closed", f"Closed desktop timer `{timer_id}`.")
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Alerts(bot))
