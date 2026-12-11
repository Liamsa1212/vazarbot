"""Appointment scheduling commands (!doctor, !paramedic, !appointment) with Google Calendar sync."""

from __future__ import annotations

from discord.ext import commands
from loguru import logger

from bot.bot_config import bot_config
from util import (
    ApiError,
    GoogleCalendarError,
    discord_timestamp,
    error_embed,
    parse_patient_and_schedule,
    success_embed,
)


class Appointments(commands.Cog, name="Appointments"):
    """Schedule patient appointments with medical staff and sync to Google Calendar."""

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

    async def _schedule_appointment(
        self,
        ctx: commands.Context,
        role: str,
        raw_input: str,
    ) -> None:
        try:
            patient, run_at = parse_patient_and_schedule(raw_input)
        except ValueError as exc:
            await ctx.send(embed=error_embed("Invalid Appointment Format", str(exc)))
            return

        title = f"{patient} has an appointment with the {role}"
        try:
            job = await self._api.add_notification(
                title=title,
                run_at=run_at,
                severity="urgent",
                subtitle=f"{role.title()} Appointment",
                author=str(ctx.author),
            )
            logger.info(f"Scheduled {role} appointment {job.get('job_id')} for {patient}")
        except ApiError as exc:
            await ctx.send(embed=error_embed("Failed to Schedule Appointment", str(exc)))
            return

        job_id = str(job.get("job_id", "unknown"))
        calendar_line = ""
        cal = self._calendar
        if cal is not None and cal.is_ready():
            try:
                event = await cal.create_appointment_event(
                    role=role,
                    patient=patient,
                    start_time=run_at,
                    job_id=job_id,
                    author=str(ctx.author),
                )
                link_part = f" ([Open]({event.html_link}))" if event.html_link else ""
                calendar_line = f"\n📅 **Google Calendar:** `{event.summary}`{link_part}"
            except GoogleCalendarError as exc:
                logger.warning(f"Google Calendar sync failed for {job_id}: {exc}")
                calendar_line = f"\n⚠️ **Google Calendar:** Sync failed (`{exc}`)"
        elif cal is not None and self._cfg.calendar_enabled:
            calendar_line = f"\n📅 **Google Calendar:** Not configured (`{ctx.clean_prefix}calendar`)"

        await ctx.send(
            embed=success_embed(
                f"{role.title()} Appointment Scheduled",
                f"**Patient:** {patient}\n"
                f"🕒 {discord_timestamp(run_at)}\n"
                f"🆔 Job ID: `{job_id}`"
                f"{calendar_line}",
                footer=f"Cancel with {ctx.clean_prefix}cancel {job_id}",
            )
        )

    @commands.command(
        name="doctor",
        aliases=["doc"],
        usage="<patient> <in duration | at time | tomorrow [at] time>",
        help="Schedule a doctor appointment and sync '<patient> בתור לרופא' to Google Calendar.",
        extras={
            "examples": [
                "{p}doctor 41 at 15:30",
                "{p}doctor Alex Rivera in 20m",
                "{p}doctor Jane tomorrow at 9:30am",
            ]
        },
    )
    async def doctor(self, ctx: commands.Context, *, patient_and_time: str) -> None:
        await self._schedule_appointment(ctx, "doctor", patient_and_time)

    @commands.command(
        name="paramedic",
        aliases=["medic", "para"],
        usage="<patient> <in duration | at time | tomorrow [at] time>",
        help="Schedule a paramedic appointment and sync '<patient> בתור לחובש' to Google Calendar.",
        extras={
            "examples": [
                "{p}paramedic 41 at 15:30",
                "{p}paramedic 67 in 3s",
                "{p}paramedic Sam in 15 minutes",
            ]
        },
    )
    async def paramedic(self, ctx: commands.Context, *, patient_and_time: str) -> None:
        await self._schedule_appointment(ctx, "paramedic", patient_and_time)

    @commands.command(
        name="appointment",
        aliases=["appt"],
        usage="<specialist> <patient> <in duration | at time | tomorrow [at] time>",
        help="Schedule an appointment with any custom specialist and sync it to Google Calendar.",
        extras={
            "examples": [
                "{p}appointment nurse Alex in 10m",
                "{p}appointment dentist Maya tomorrow at 11:00",
            ]
        },
    )
    async def appointment(
        self,
        ctx: commands.Context,
        specialist: str,
        *,
        patient_and_time: str,
    ) -> None:
        await self._schedule_appointment(ctx, specialist.lower(), patient_and_time)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Appointments(bot))
