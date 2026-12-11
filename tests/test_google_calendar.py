"""Unit tests for Google Calendar appointment sync, link store, and bot integration."""

from __future__ import annotations

import asyncio
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bot.bot import VazarBot  # noqa: E402
from bot.bot_config import BotConfig  # noqa: E402
from util.google_calendar import (  # noqa: E402
    GoogleCalendarService,
    format_appointment_summary,
)


def _make_ctx(bot: VazarBot, *, is_admin: bool = True) -> MagicMock:
    ctx = MagicMock()
    ctx.bot = bot
    ctx.clean_prefix = bot.config.prefix
    ctx.author = MagicMock()
    ctx.author.__str__ = lambda _self: "alice"
    ctx.author.guild_permissions.administrator = is_admin
    ctx.guild = MagicMock()
    ctx.send = AsyncMock()
    return ctx


class GoogleCalendarTests(unittest.TestCase):
    def test_format_appointment_summary(self) -> None:
        self.assertEqual(format_appointment_summary("doctor", "41"), "41 בתור לרופא")
        self.assertEqual(format_appointment_summary("paramedic", "41"), "41 בתור לחובש")
        self.assertEqual(format_appointment_summary("dentist", "Maya"), "Maya בתור לdentist")

    def test_create_and_delete_linked_calendar_event(self) -> None:
        async def run_check() -> None:
            with tempfile.TemporaryDirectory() as tmpdir:
                tmp = Path(tmpdir)
                creds_file = tmp / "service_account.json"
                creds_file.write_text("{}", encoding="utf-8")

                cfg = BotConfig(
                    config_file=tmp / "cfg.json",
                    calendar_credentials_path=str(creds_file),
                    calendar_links_file=tmp / "links.json",
                    calendar_id="team@group.calendar.google.com",
                    calendar_event_minutes=30,
                )

                inserted_bodies: list[dict] = []
                deleted_ids: list[str] = []

                fake_events = MagicMock()

                def insert_fn(**kwargs):
                    inserted_bodies.append(kwargs)
                    call = MagicMock()
                    call.execute.return_value = {
                        "id": "gcal_evt_1",
                        "summary": kwargs["body"]["summary"],
                        "htmlLink": "https://calendar.google.com/event?eid=1",
                    }
                    return call

                def delete_fn(**kwargs):
                    deleted_ids.append(kwargs["eventId"])
                    call = MagicMock()
                    call.execute.return_value = None
                    return call

                fake_events.insert.side_effect = insert_fn
                fake_events.delete.side_effect = delete_fn
                fake_service = MagicMock()
                fake_service.events.return_value = fake_events

                cal = GoogleCalendarService(config=cfg, client_factory=lambda _path: fake_service)
                self.assertTrue(cal.is_ready())

                start = datetime(2026, 12, 11, 15, 30, 0, tzinfo=timezone.utc)
                res = await cal.create_appointment_event(
                    role="doctor",
                    patient="41",
                    start_time=start,
                    job_id="job41",
                    author="alice",
                )
                self.assertEqual(res.summary, "41 בתור לרופא")
                self.assertEqual(inserted_bodies[0]["calendarId"], "team@group.calendar.google.com")
                self.assertEqual(inserted_bodies[0]["body"]["summary"], "41 בתור לרופא")
                self.assertEqual(inserted_bodies[0]["body"]["end"]["dateTime"], "2026-12-11T16:00:00+00:00")

                removed = await cal.delete_linked_event("job41")
                self.assertTrue(removed)
                self.assertEqual(deleted_ids, ["gcal_evt_1"])
                self.assertFalse(await cal.delete_linked_event("job41"))

        asyncio.run(run_check())

    def test_doctor_paramedic_and_cancel_sync_via_commands(self) -> None:
        async def run_check() -> None:
            with tempfile.TemporaryDirectory() as tmpdir:
                tmp = Path(tmpdir)
                creds_file = tmp / "service_account.json"
                creds_file.write_text("{}", encoding="utf-8")

                cfg = BotConfig(
                    config_file=tmp / "cfg.json",
                    calendar_credentials_path=str(creds_file),
                    calendar_links_file=tmp / "links.json",
                )

                created_summaries: list[str] = []
                deleted_ids: list[str] = []

                def make_fake_service(_path: str):
                    events = MagicMock()

                    def insert_fn(**kwargs):
                        summary = kwargs["body"]["summary"]
                        created_summaries.append(summary)
                        call = MagicMock()
                        call.execute.return_value = {
                            "id": f"evt_{len(created_summaries)}",
                            "summary": summary,
                            "htmlLink": "https://calendar.google.com/event?eid=test",
                        }
                        return call

                    def delete_fn(**kwargs):
                        deleted_ids.append(kwargs["eventId"])
                        call = MagicMock()
                        call.execute.return_value = None
                        return call

                    events.insert.side_effect = insert_fn
                    events.delete.side_effect = delete_fn
                    svc = MagicMock()
                    svc.events.return_value = events
                    return svc

                cal = GoogleCalendarService(config=cfg, client_factory=make_fake_service)
                api = MagicMock()
                api.close = AsyncMock()
                api.add_notification = AsyncMock(side_effect=[{"job_id": "j_doc"}, {"job_id": "j_para"}])
                api.cancel_job = AsyncMock(return_value={"cancelled": True})

                bot = VazarBot(config=cfg, api_client=api, calendar_service=cal)
                try:
                    await bot.setup_hook()
                    ctx = _make_ctx(bot, is_admin=True)

                    await bot.get_command("doctor")(ctx, patient_and_time="41 in 10m")
                    doc_embed = ctx.send.call_args.kwargs["embed"]
                    self.assertIn("41 בתור לרופא", doc_embed.description)

                    await bot.get_command("paramedic")(ctx, patient_and_time="41 in 20m")
                    para_embed = ctx.send.call_args.kwargs["embed"]
                    self.assertIn("41 בתור לחובש", para_embed.description)

                    self.assertEqual(created_summaries, ["41 בתור לרופא", "41 בתור לחובש"])

                    await bot.get_command("cancel")(ctx, "j_doc")
                    self.assertEqual(deleted_ids, ["evt_1"])
                    self.assertIn("Google Calendar", ctx.send.call_args.kwargs["embed"].description)

                    await bot.get_command("calendar")(ctx, "duration", value="45")
                    self.assertEqual(cfg.calendar_event_minutes, 45)

                    await bot.get_command("calendar")(ctx, "test")
                    self.assertIn("Google Calendar Test Passed", ctx.send.call_args.kwargs["embed"].title)
                    self.assertEqual(created_summaries[-1], "TEST-41 בתור לרופא")
                finally:
                    await bot.close()

        asyncio.run(run_check())


if __name__ == "__main__":
    unittest.main()
