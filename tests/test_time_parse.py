"""Unit tests for VazarBot time and argument parsing."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from util.time_parse import (  # noqa: E402
    extract_duration_prefix,
    format_duration,
    parse_duration,
    parse_patient_and_schedule,
    parse_schedule_input,
)


class TimeParseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 11, 14, 0, 0, tzinfo=timezone.utc)

    def test_parse_duration_variants_and_words(self) -> None:
        self.assertEqual(parse_duration("45s"), 45)
        self.assertEqual(parse_duration("10m"), 600)
        self.assertEqual(parse_duration("1h30m"), 5400)
        self.assertEqual(parse_duration("1h 30m 5s"), 5405)
        self.assertEqual(parse_duration("2d"), 172800)
        self.assertEqual(parse_duration("10 minutes"), 600)
        self.assertEqual(parse_duration("1 hour 30 mins"), 5400)

    def test_extract_duration_prefix_with_title(self) -> None:
        secs, title = extract_duration_prefix("1h 30m Deep work focus")
        self.assertEqual(secs, 5400)
        self.assertEqual(title, "Deep work focus")

        secs2, title2 = extract_duration_prefix("25 minutes")
        self.assertEqual(secs2, 1500)
        self.assertEqual(title2, "")

    def test_parse_duration_rejects_invalid(self) -> None:
        for bad in ("", "0m", "10x", "10m junk", "abc"):
            with self.assertRaises(ValueError):
                parse_duration(bad)

    def test_format_duration(self) -> None:
        self.assertEqual(format_duration(0), "0s")
        self.assertEqual(format_duration(5405), "1h 30m 5s")

    def test_parse_schedule_in_multiword_no_quotes(self) -> None:
        parsed = parse_schedule_input("in 1h 15m Deploy backend release", tz="UTC", now=self.now)
        self.assertEqual(parsed.run_at, datetime(2026, 12, 11, 15, 15, 0, tzinfo=timezone.utc))
        self.assertEqual(parsed.message, "Deploy backend release")

        words = parse_schedule_input("in 10 minutes Standup", tz="UTC", now=self.now)
        self.assertEqual(words.run_at, datetime(2026, 12, 11, 14, 10, 0, tzinfo=timezone.utc))
        self.assertEqual(words.message, "Standup")

    def test_parse_schedule_at_24h_and_12h_rollover(self) -> None:
        same_day = parse_schedule_input("at 16:30 Daily sync", tz="UTC", now=self.now)
        self.assertEqual(same_day.run_at, datetime(2026, 12, 11, 16, 30, 0, tzinfo=timezone.utc))

        pm = parse_schedule_input("at 2:30pm Afternoon sync", tz="UTC", now=self.now)
        self.assertEqual(pm.run_at, datetime(2026, 12, 11, 14, 30, 0, tzinfo=timezone.utc))
        self.assertEqual(pm.message, "Afternoon sync")

        next_day = parse_schedule_input("at 9am Morning standup", tz="UTC", now=self.now)
        self.assertEqual(next_day.run_at, datetime(2026, 12, 12, 9, 0, 0, tzinfo=timezone.utc))

    def test_parse_schedule_tomorrow_and_date(self) -> None:
        tmrw = parse_schedule_input("tomorrow at 08:15 Breakfast", tz="UTC", now=self.now)
        self.assertEqual(tmrw.run_at, datetime(2026, 12, 12, 8, 15, 0, tzinfo=timezone.utc))
        self.assertEqual(tmrw.message, "Breakfast")

        dated = parse_schedule_input("2026-12-25 10:00 Holiday check", tz="UTC", now=self.now)
        self.assertEqual(dated.run_at, datetime(2026, 12, 25, 10, 0, 0, tzinfo=timezone.utc))
        self.assertEqual(dated.message, "Holiday check")

    def test_parse_schedule_missing_message_raises(self) -> None:
        with self.assertRaises(ValueError):
            parse_schedule_input("in 10m", tz="UTC", now=self.now)

    def test_parse_patient_and_schedule_handles_in_at_and_quotes(self) -> None:
        patient, run_at = parse_patient_and_schedule("Alex Rivera in 20m", tz="UTC", now=self.now)
        self.assertEqual(patient, "Alex Rivera")
        self.assertEqual(run_at, datetime(2026, 12, 11, 14, 20, 0, tzinfo=timezone.utc))

        # Unquoted name containing "in" should still split on the trailing schedule
        patient_in, run_at_in = parse_patient_and_schedule("Pat in Room 2 at 2:30pm", tz="UTC", now=self.now)
        self.assertEqual(patient_in, "Pat in Room 2")
        self.assertEqual(run_at_in, datetime(2026, 12, 11, 14, 30, 0, tzinfo=timezone.utc))

        # Quoted name containing schedule keywords
        quoted, run_at_q = parse_patient_and_schedule('"Cat at Gate" in 5m', tz="UTC", now=self.now)
        self.assertEqual(quoted, "Cat at Gate")
        self.assertEqual(run_at_q, datetime(2026, 12, 11, 14, 5, 0, tzinfo=timezone.utc))

        with self.assertRaises(ValueError):
            parse_patient_and_schedule("Alex in 10m extra", tz="UTC", now=self.now)


if __name__ == "__main__":
    unittest.main()
