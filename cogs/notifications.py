"""Commands for scheduling, listing, and cancelling desktop notifications."""

from __future__ import annotations

from datetime import datetime

from discord.ext import commands
from loguru import logger

from bot.bot_config import bot_config
from util import (
    ApiError,
    GoogleCalendarError,
    discord_timestamp,
    error_embed,
    info_embed,
    parse_schedule_input,
    success_embed,
)

MAX_EMBED_JOBS = 15
MAX_TITLE_CHARS = 80
MAX_DESCRIPTION_CHARS = 3800


def _truncate(text: str, limit: int = MAX_TITLE_CHARS) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


class Notifications(commands.Cog, name="Notifications"):
    """Schedule, inspect, and cancel desktop reminders."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @property
    def _cfg(self):
        return getattr(self.bot, "config", bot_config)

    @property
    def _api(self):
        return self.bot.api_client

    @property
    def _calendar(self):
        return getattr(self.bot, "calendar_service", None)

    @commands.command(
        name="notify",
        aliases=["notification", "remind", "reminder"],
        usage="<in duration | at time | tomorrow [at] time> <title>",
        help="Schedule a desktop alert window for a future time. Supports 24h, am/pm, and word durations.",
        extras={
            "examples": [
                "{p}notify in 10m Standup meeting",
                "{p}notify in 10 minutes Standup meeting",
                "{p}notify in 1h 30m Deploy backend",
                "{p}notify at 2:30pm Daily Sync",
                "{p}notify tomorrow at 09:00 Weekly review",
            ]
        },
    )
    async def notify(self, ctx: commands.Context, *, schedule_and_title: str) -> None:
        try:
            parsed = parse_schedule_input(schedule_and_title)
        except ValueError as exc:
            await ctx.send(embed=error_embed("Invalid Schedule", str(exc)))
            return

        try:
            job = await self._api.add_notification(
                title=parsed.message,
                run_at=parsed.run_at,
                severity="warning",
                subtitle="Scheduled Reminder",
                author=str(ctx.author),
            )
            logger.info(f"Scheduled job {job.get('job_id')} by {ctx.author}")
        except ApiError as exc:
            await ctx.send(embed=error_embed("Failed to Schedule Notification", str(exc)))
            return

        job_id = job.get("job_id", "unknown")
        embed = success_embed(
            "Notification Scheduled",
            f"**{parsed.message}**\n"
            f"🕒 {discord_timestamp(parsed.run_at)}\n"
            f"🆔 Job ID: `{job_id}`",
            footer=f"Cancel anytime with {ctx.clean_prefix}cancel {job_id}",
        )
        await ctx.send(embed=embed)

    @commands.command(
        name="jobs",
        aliases=["list", "reminders", "scheduled"],
        usage="",
        help="List all pending scheduled notifications and their job IDs.",
        extras={
            "examples": [
                "{p}jobs",
                "{p}reminders",
            ]
        },
    )
    async def list_jobs(self, ctx: commands.Context) -> None:
        try:
            jobs = await self._api.list_jobs()
        except ApiError as exc:
            await ctx.send(embed=error_embed("Failed to Fetch Jobs", str(exc)))
            return

        if not jobs:
            await ctx.send(
                embed=info_embed(
                    "📅 Scheduled Notifications",
                    f"No notifications scheduled. Create one with `{ctx.clean_prefix}notify in 10m Standup`.",
                )
            )
            return

        lines: list[str] = []
        total_len = 0
        shown = 0
        for idx, job in enumerate(jobs[:MAX_EMBED_JOBS], start=1):
            job_id = job.get("job_id", "?")
            name = _truncate(str(job.get("name", "Untitled")))
            raw_time = job.get("job_time", "")
            meta = job.get("metadata") or {}
            author = meta.get("author")
            by_str = f" • by `{author}`" if author else ""
            try:
                dt = datetime.fromisoformat(raw_time)
                when_str = discord_timestamp(dt)
            except Exception:
                when_str = f"`{raw_time}`"

            entry = f"**{idx}.** `{job_id}` — **{name}**{by_str}\n   🕒 {when_str}"
            if total_len + len(entry) + 1 > MAX_DESCRIPTION_CHARS:
                break
            lines.append(entry)
            total_len += len(entry) + 1
            shown += 1

        footer = f"Showing {shown} of {len(jobs)} job(s) • {ctx.clean_prefix}cancel <job_id>"
        await ctx.send(
            embed=info_embed("📅 Scheduled Notifications", "\n".join(lines), footer=footer)
        )

    @commands.command(
        name="cancel",
        aliases=["unschedule", "rm"],
        usage="<job_id | all>",
        help="Cancel a scheduled notification by job ID (`all` requires administrator permissions).",
        extras={
            "examples": [
                "{p}cancel a1b2c3d4",
                "{p}cancel all",
            ]
        },
    )
    async def cancel_job(self, ctx: commands.Context, target: str) -> None:
        if target.lower() == "all":
            if ctx.guild is not None and not ctx.author.guild_permissions.administrator:
                await ctx.send(
                    embed=error_embed(
                        "Permission Denied",
                        "Only administrators can run `cancel all`. Cancel individual jobs with their ID.",
                    )
                )
                return
            try:
                result = await self._api.clear_jobs()
            except ApiError as exc:
                await ctx.send(embed=error_embed("Cancel Failed", str(exc)))
                return
            cleared = result.get("cleared", 0)
            cal_line = ""
            if self._calendar is not None:
                removed_events = await self._calendar.delete_all_linked_events()
                if removed_events:
                    cal_line = f"\n📅 Removed **{removed_events}** linked Google Calendar event(s)."
            await ctx.send(
                embed=success_embed(
                    "Jobs Cleared",
                    f"Cancelled **{cleared}** scheduled notification(s).{cal_line}",
                )
            )
            return

        try:
            await self._api.cancel_job(target)
        except ApiError as exc:
            await ctx.send(embed=error_embed("Cancel Failed", str(exc)))
            return

        cal_line = ""
        if self._calendar is not None:
            try:
                if await self._calendar.delete_linked_event(target):
                    cal_line = "\n📅 Removed linked Google Calendar event."
            except GoogleCalendarError as exc:
                cal_line = f"\n⚠️ Could not remove Google Calendar event (`{exc}`)."

        await ctx.send(
            embed=success_embed(
                "Notification Cancelled",
                f"Removed scheduled job `{target}`.{cal_line}",
            )
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Notifications(bot))
