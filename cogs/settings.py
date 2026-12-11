"""Bot configuration, calendar, and health diagnostic commands."""

from __future__ import annotations

from datetime import datetime, timedelta

from discord.ext import commands

from bot.bot_config import bot_config
from util import ApiError, GoogleCalendarError, error_embed, info_embed, success_embed
from util.time_parse import resolve_timezone


class Settings(commands.Cog, name="Settings"):
    """View and update VazarBot runtime configuration and connectivity."""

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
        name="prefix",
        usage="<new_prefix>",
        help="Change and persist the bot command prefix (administrator only).",
        extras={
            "examples": [
                "{p}prefix ?",
                "{p}prefix v!",
            ]
        },
    )
    @commands.has_permissions(administrator=True)
    async def set_prefix(self, ctx: commands.Context, new_prefix: str) -> None:
        old = self._cfg.prefix
        try:
            updated = self._cfg.set_prefix(new_prefix)
        except ValueError as exc:
            await ctx.send(embed=error_embed("Invalid Prefix", str(exc)))
            return

        await ctx.send(
            embed=success_embed(
                "Prefix Updated",
                f"Command prefix changed from `{old}` to `{updated}` and saved.",
            )
        )

    @commands.command(
        name="unknown",
        usage="<on | off>",
        help="Toggle whether unrecognized !commands trigger a hint reply (administrator only).",
        extras={
            "examples": [
                "{p}unknown off",
                "{p}unknown on",
            ]
        },
    )
    @commands.has_permissions(administrator=True)
    async def set_unknown(self, ctx: commands.Context, mode: str) -> None:
        normalized = mode.strip().lower()
        if normalized not in {"on", "off", "true", "false", "yes", "no"}:
            await ctx.send(embed=error_embed("Invalid Option", "Use `on` or `off`."))
            return
        enabled = normalized in {"on", "true", "yes"}
        self._cfg.set_reply_unknown_command(enabled)
        state = "enabled" if enabled else "disabled"
        await ctx.send(embed=success_embed("Unknown-Command Replies Updated", f"Replies are now **{state}**."))

    @commands.command(
        name="config",
        aliases=["settings", "status"],
        usage="",
        help="Show current bot settings and live VazarApp API status.",
        extras={
            "examples": [
                "{p}config",
            ]
        },
    )
    async def show_config(self, ctx: commands.Context) -> None:
        try:
            health = await self._api.health()
            pending = health.get("pending_jobs", 0)
            api_status = f"🟢 Online (`{pending}` pending job(s))"
        except ApiError:
            api_status = "🔴 Offline / Unreachable"

        auth_label = "Enabled" if self._cfg.api_key else "Disabled"
        unknown_label = "On" if self._cfg.reply_unknown_command else "Off"
        cal_ready = self._calendar.is_ready() if self._calendar is not None else False
        cal_label = (
            "🟢 Ready"
            if cal_ready
            else ("⏸️ Disabled" if not self._cfg.calendar_enabled else "🟡 Not configured")
        )
        embed = info_embed(
            "⚙️ VazarBot Configuration",
            (
                f"**Prefix:** `{self._cfg.prefix}`\n"
                f"**VazarApp URL:** `{self._cfg.api_url}`\n"
                f"**API Key Auth:** `{auth_label}`\n"
                f"**Reply Unknown Commands:** `{unknown_label}`\n"
                f"**Google Calendar Sync:** {cal_label}\n"
                f"**VazarApp Status:** {api_status}"
            ),
        )
        await ctx.send(embed=embed)

    @commands.command(
        name="calendar",
        aliases=["gcal", "cal"],
        usage="[status | on | off | id <calendar_id> | duration <minutes> | test]",
        help="View, test, or configure Google Calendar sync for appointments (subcommands except `status` require admin).",
        extras={
            "examples": [
                "{p}calendar",
                "{p}calendar test",
                "{p}calendar on",
                "{p}calendar off",
                "{p}calendar id your.email@gmail.com",
                "{p}calendar duration 30",
            ]
        },
    )
    async def calendar_cmd(self, ctx: commands.Context, action: str = "status", *, value: str = "") -> None:
        act = action.strip().lower()
        if act == "status":
            summary = (
                self._calendar.status_summary()
                if self._calendar is not None
                else {
                    "enabled": self._cfg.calendar_enabled,
                    "sdk_available": False,
                    "credentials_path": self._cfg.calendar_credentials_path,
                    "credentials_exist": False,
                    "calendar_id": self._cfg.calendar_id,
                    "event_minutes": self._cfg.calendar_event_minutes,
                    "ready": False,
                }
            )
            ready_badge = "🟢 Ready" if summary["ready"] else "🟡 Not Ready"
            creds_badge = "✅ Found" if summary["credentials_exist"] else "❌ Missing"
            sdk_badge = "✅ Installed" if summary["sdk_available"] else "❌ Missing (`pip install -r requirements.txt`)"
            await ctx.send(
                embed=info_embed(
                    "📅 Google Calendar Sync",
                    (
                        f"**Status:** {ready_badge}\n"
                        f"**Enabled:** `{'Yes' if summary['enabled'] else 'No'}`\n"
                        f"**Google SDK:** {sdk_badge}\n"
                        f"**Service Account Key:** `{summary['credentials_path']}` ({creds_badge})\n"
                        f"**Calendar ID:** `{summary['calendar_id']}`\n"
                        f"**Event Duration:** `{summary['event_minutes']}m`\n\n"
                        "**Event Titles:**\n"
                        "• `!doctor <patient>` → `<patient> בתור לרופא`\n"
                        "• `!paramedic <patient>` → `<patient> בתור לחובש`"
                    ),
                )
            )
            return

        if ctx.guild is not None and not ctx.author.guild_permissions.administrator:
            await ctx.send(
                embed=error_embed("Permission Denied", "Only administrators can change Google Calendar settings.")
            )
            return

        if act in {"on", "off"}:
            enabled = act == "on"
            self._cfg.set_calendar_enabled(enabled)
            await ctx.send(
                embed=success_embed(
                    "Google Calendar Sync Updated",
                    f"Appointment calendar sync is now **{'enabled' if enabled else 'disabled'}**.",
                )
            )
            return

        if act == "id":
            try:
                updated = self._cfg.set_calendar_id(value)
            except ValueError as exc:
                await ctx.send(embed=error_embed("Invalid Calendar ID", str(exc)))
                return
            await ctx.send(
                embed=success_embed("Calendar ID Updated", f"Target Google Calendar set to `{updated}`.")
            )
            return

        if act == "duration":
            try:
                mins = int(value.strip())
                updated = self._cfg.set_calendar_duration(mins)
            except ValueError as exc:
                await ctx.send(embed=error_embed("Invalid Duration", str(exc)))
                return
            await ctx.send(
                embed=success_embed("Calendar Duration Updated", f"Default event duration set to `{updated}m`.")
            )
            return

        if act == "test":
            if self._calendar is None or not self._calendar.is_ready():
                await ctx.send(
                    embed=error_embed(
                        "Google Calendar Not Ready",
                        f"Run `{ctx.clean_prefix}calendar` to check missing SDK or `service_account.json`.",
                    )
                )
                return
            start_at = datetime.now(resolve_timezone()) + timedelta(minutes=5)
            try:
                event = await self._calendar.create_appointment_event(
                    role="doctor",
                    patient="TEST-41",
                    start_time=start_at,
                    author=str(ctx.author),
                )
            except GoogleCalendarError as exc:
                await ctx.send(embed=error_embed("Google Calendar Test Failed", str(exc)))
                return
            link_part = f"\n🔗 [Open Event]({event.html_link})" if event.html_link else ""
            await ctx.send(
                embed=success_embed(
                    "Google Calendar Test Passed",
                    f"Created test event `{event.summary}` on `{self._cfg.calendar_id}`.{link_part}",
                )
            )
            return

        await ctx.send(
            embed=error_embed(
                "Unknown Calendar Subcommand",
                f"Use `{ctx.clean_prefix}calendar`, `status`, `on`, `off`, `id <calendar_id>`, `duration <minutes>`, or `test`.",
            )
        )

    @commands.command(
        name="ping",
        usage="",
        help="Check Discord gateway latency and VazarApp API responsiveness.",
        extras={
            "examples": [
                "{p}ping",
            ]
        },
    )
    async def ping(self, ctx: commands.Context) -> None:
        discord_ms = round(self.bot.latency * 1000)
        try:
            health = await self._api.health()
            api_line = f"🟢 Online (uptime `{health.get('uptime_seconds', '?')}s`)"
        except ApiError as exc:
            api_line = f"🔴 Offline ({exc})"

        await ctx.send(
            embed=info_embed(
                "🏓 Pong!",
                f"**Discord Latency:** `{discord_ms} ms`\n**VazarApp API:** {api_line}",
            )
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Settings(bot))
