"""Unit tests for VazarBot config, popup parsing, cogs, and help command."""

from __future__ import annotations

import asyncio
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bot.bot import VazarBot  # noqa: E402
from bot.bot_config import BotConfig  # noqa: E402
from cogs.popup import parse_popup_args  # noqa: E402


class BotAndCommandsTests(unittest.TestCase):
    def test_bot_config_persistence_and_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = Path(tmpdir) / "bot_config.json"
            cfg = BotConfig(config_file=cfg_path)
            cfg.set_prefix("?")
            cfg.set_calendar_duration(45)

            reloaded = BotConfig(config_file=cfg_path)
            reloaded.load()
            self.assertEqual(reloaded.prefix, "?")
            self.assertEqual(reloaded.calendar_event_minutes, 45)

            with self.assertRaises(ValueError):
                cfg.set_prefix("bad prefix")
            with self.assertRaises(ValueError):
                cfg.set_calendar_duration(2)

    def test_parse_popup_args(self) -> None:
        self.assertEqual(parse_popup_args("Server is down"), ("urgent", "Server is down"))
        self.assertEqual(parse_popup_args("warning Take a break"), ("warning", "Take a break"))
        self.assertEqual(parse_popup_args("INFO Build passed"), ("info", "Build passed"))
        with self.assertRaises(ValueError):
            parse_popup_args("   ")

    def test_bot_loads_cogs_and_renders_help_embeds(self) -> None:
        async def run_check() -> None:
            bot = VazarBot()
            try:
                await bot.setup_hook()
                cmd_names = {cmd.name for cmd in bot.commands}
                self.assertTrue(
                    {
                        "notify",
                        "jobs",
                        "cancel",
                        "doctor",
                        "paramedic",
                        "appointment",
                        "popup",
                        "timer",
                        "timers",
                        "stoptimer",
                        "calendar",
                        "prefix",
                        "unknown",
                        "config",
                        "ping",
                        "help",
                    }.issubset(cmd_names)
                )
                self.assertNotIn("timezone", cmd_names)

                dest = MagicMock()
                dest.send = AsyncMock()
                ctx = MagicMock()
                ctx.bot = bot
                ctx.clean_prefix = "!"

                help_cmd = bot.help_command.copy()
                help_cmd.context = ctx
                help_cmd.get_destination = lambda: dest

                await help_cmd.send_command_help(bot.get_command("notify"))
                dest.send.assert_awaited_once()
                sent_embed = dest.send.call_args.kwargs["embed"]
                self.assertIn("!notify", sent_embed.title)
                field_names = [f.name for f in sent_embed.fields]
                self.assertIn("Usage", field_names)
                self.assertIn("Examples", field_names)

                suggestion = await help_cmd.command_not_found("notfy")
                self.assertIn("!notify", suggestion)
            finally:
                await bot.close()

        asyncio.run(run_check())


if __name__ == "__main__":
    unittest.main()
