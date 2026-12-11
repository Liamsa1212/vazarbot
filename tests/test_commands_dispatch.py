"""Unit tests for VazarBot command execution, permissions, and error handling."""

from __future__ import annotations

import asyncio
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from discord.ext import commands

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bot.bot import VazarBot  # noqa: E402
from bot.bot_config import BotConfig  # noqa: E402


def _make_ctx(bot: VazarBot, *, is_admin: bool = True, in_guild: bool = True) -> MagicMock:
    ctx = MagicMock()
    ctx.bot = bot
    ctx.clean_prefix = bot.config.prefix
    ctx.author = MagicMock()
    ctx.author.__str__ = lambda _self: "alice"
    ctx.author.guild_permissions.administrator = is_admin
    ctx.guild = MagicMock() if in_guild else None
    ctx.send = AsyncMock()
    return ctx


class CommandsDispatchTests(unittest.TestCase):
    def test_command_flows_and_permissions(self) -> None:
        async def run_check() -> None:
            with tempfile.TemporaryDirectory() as tmpdir:
                cfg = BotConfig(config_file=Path(tmpdir) / "cfg.json")
                api = MagicMock()
                api.close = AsyncMock()
                api.add_notification = AsyncMock(return_value={"job_id": "job99"})
                api.list_jobs = AsyncMock(
                    return_value=[
                        {
                            "job_id": "job99",
                            "name": "A" * 120,
                            "job_time": "2026-12-11T15:00:00+00:00",
                            "metadata": {"author": "alice"},
                        }
                    ]
                )
                api.cancel_job = AsyncMock(return_value={"cancelled": True})
                api.clear_jobs = AsyncMock(return_value={"cleared": 3})
                api.popup = AsyncMock(return_value={"status": "ok"})
                api.start_timer = AsyncMock(
                    return_value={"timer_id": "tmr1", "ends_at": "2026-12-11T15:30:00+00:00"}
                )
                api.list_timers = AsyncMock(
                    return_value=[{"timer_id": "tmr1", "title": "Deep work", "ends_at": "2026-12-11T15:30:00+00:00"}]
                )
                api.stop_timer = AsyncMock(return_value={"stopped": True})

                bot = VazarBot(config=cfg, api_client=api)
                try:
                    await bot.setup_hook()
                    ctx = _make_ctx(bot, is_admin=True)

                    # !notify
                    await bot.get_command("notify")(ctx, schedule_and_title="in 10m Standup sync")
                    api.add_notification.assert_awaited_once()
                    self.assertIn("job99", ctx.send.call_args.kwargs["embed"].description)

                    # !jobs (truncates long titles and shows author)
                    ctx.send.reset_mock()
                    await bot.get_command("jobs")(ctx)
                    jobs_embed = ctx.send.call_args.kwargs["embed"]
                    self.assertIn("by `alice`", jobs_embed.description)
                    self.assertIn("…", jobs_embed.description)

                    # !cancel all denied for non-admin
                    non_admin_ctx = _make_ctx(bot, is_admin=False)
                    await bot.get_command("cancel")(non_admin_ctx, "all")
                    api.clear_jobs.assert_not_awaited()
                    self.assertIn("Permission Denied", non_admin_ctx.send.call_args.kwargs["embed"].title)

                    # !cancel all allowed for admin
                    await bot.get_command("cancel")(ctx, "all")
                    api.clear_jobs.assert_awaited_once()

                    # !timer multi-token duration
                    await bot.get_command("timer")(ctx, duration_and_title="1h 30m Deep work")
                    api.start_timer.assert_awaited_once_with(title="Deep work", duration_seconds=5400)

                    # !timers and !stoptimer
                    await bot.get_command("timers")(ctx)
                    api.list_timers.assert_awaited_once()
                    await bot.get_command("stoptimer")(ctx, "tmr1")
                    api.stop_timer.assert_awaited_once_with("tmr1")

                    # !unknown off silences CommandNotFound
                    await bot.get_command("unknown")(ctx, "off")
                    self.assertFalse(cfg.reply_unknown_command)
                    silent_ctx = _make_ctx(bot)
                    silent_ctx.invoked_with = "nope"
                    await bot.on_command_error(silent_ctx, commands.CommandNotFound())
                    silent_ctx.send.assert_not_awaited()
                finally:
                    await bot.close()

        asyncio.run(run_check())


if __name__ == "__main__":
    unittest.main()
