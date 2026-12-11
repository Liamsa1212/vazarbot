"""Natural time and command argument parsing utilities."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

_COMPACT_DURATION_RE = re.compile(r"^(?:\d+[dhms])+$", re.IGNORECASE)
_COMPACT_PART_RE = re.compile(r"(\d+)([dhms])", re.IGNORECASE)
_NUMBER_RE = re.compile(r"^\d+$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_24_RE = re.compile(r"^(\d{1,2}):(\d{2})$")
_TIME_12_RE = re.compile(r"^(\d{1,2})(?::(\d{2}))?(am|pm)$", re.IGNORECASE)

_UNIT_SECONDS = {
    "d": 86400,
    "h": 3600,
    "m": 60,
    "s": 1,
}

_WORD_UNIT_MAP = {
    "d": "d",
    "day": "d",
    "days": "d",
    "h": "h",
    "hr": "h",
    "hrs": "h",
    "hour": "h",
    "hours": "h",
    "m": "m",
    "min": "m",
    "mins": "m",
    "minute": "m",
    "minutes": "m",
    "s": "s",
    "sec": "s",
    "secs": "s",
    "second": "s",
    "seconds": "s",
}


@dataclass(frozen=True)
class ParsedSchedule:
    """Result of parsing a schedule expression and trailing message."""

    run_at: datetime
    message: str


def resolve_timezone(tz: str | None = None):
    """Return tzinfo for tz, defaulting to Israel time (Asia/Jerusalem) or system local."""
    if tz:
        if tz.strip().upper() == "UTC":
            return timezone.utc
        try:
            return ZoneInfo(tz)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unknown timezone '{tz}'.") from exc
    try:
        return ZoneInfo("Asia/Jerusalem")
    except ZoneInfoNotFoundError:
        return datetime.now().astimezone().tzinfo


def _consume_duration_tokens(tokens: list[str], start_idx: int = 0) -> tuple[int, int]:
    """Consume consecutive compact or word-unit duration tokens starting at start_idx.

    Returns (total_seconds, next_index).
    """
    idx = start_idx
    total = 0

    while idx < len(tokens):
        tok = tokens[idx]
        if _COMPACT_DURATION_RE.match(tok):
            for value_str, unit in _COMPACT_PART_RE.findall(tok.lower()):
                total += int(value_str) * _UNIT_SECONDS[unit]
            idx += 1
            continue

        if _NUMBER_RE.match(tok) and idx + 1 < len(tokens):
            mapped = _WORD_UNIT_MAP.get(tokens[idx + 1].lower())
            if mapped is not None:
                total += int(tok) * _UNIT_SECONDS[mapped]
                idx += 2
                continue

        break

    return total, idx


def extract_duration_prefix(raw_text: str) -> tuple[int, str]:
    """Parse leading duration tokens and return (seconds, remaining_text)."""
    tokens = raw_text.strip().split()
    if not tokens:
        raise ValueError("Missing duration. Examples: `30s`, `10m`, `1h 30m`, `10 minutes`.")

    total, next_idx = _consume_duration_tokens(tokens, 0)
    if next_idx == 0 or total <= 0:
        raise ValueError("Invalid duration. Examples: `30s`, `10m`, `1h30m`, `10 minutes`.")

    remainder = " ".join(tokens[next_idx:]).strip()
    return total, remainder


def parse_duration(text: str) -> int:
    """Parse a full duration string like '10m', '1h30m', or '10 minutes' into seconds."""
    total, remainder = extract_duration_prefix(text)
    if remainder:
        raise ValueError("Invalid duration. Examples: `30s`, `10m`, `1h30m`, `2d`, `10 minutes`.")
    return total


def format_duration(seconds: int) -> str:
    """Format a second count into a concise human-readable duration."""
    remaining = max(0, int(seconds))
    parts: list[str] = []
    for unit, unit_secs in (("d", 86400), ("h", 3600), ("m", 60), ("s", 1)):
        qty, remaining = divmod(remaining, unit_secs)
        if qty:
            parts.append(f"{qty}{unit}")
    return " ".join(parts) if parts else "0s"


def _parse_time_token(token: str) -> tuple[int, int]:
    match_12 = _TIME_12_RE.match(token.strip())
    if match_12:
        hour = int(match_12.group(1))
        minute = int(match_12.group(2) or 0)
        meridiem = match_12.group(3).lower()
        if not (1 <= hour <= 12 and 0 <= minute <= 59):
            raise ValueError(f"Time '{token}' is out of range.")
        if meridiem == "am":
            hour = 0 if hour == 12 else hour
        else:
            hour = 12 if hour == 12 else hour + 12
        return hour, minute

    match_24 = _TIME_24_RE.match(token.strip())
    if match_24:
        hour, minute = int(match_24.group(1)), int(match_24.group(2))
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError(f"Time '{token}' is out of range (00:00-23:59).")
        return hour, minute

    raise ValueError(f"Invalid time '{token}'. Use `HH:MM` or `H:MMam/pm` (e.g. `14:30` or `2:30pm`).")


def _parse_date(token: str) -> datetime:
    if not _DATE_RE.match(token):
        raise ValueError(f"Invalid date '{token}'. Use `YYYY-MM-DD`.")
    try:
        return datetime.strptime(token, "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError(f"Invalid calendar date '{token}'.") from exc


def parse_schedule_input(
    raw_text: str,
    tz: str | None = None,
    now: datetime | None = None,
    require_message: bool = True,
) -> ParsedSchedule:
    """Parse '<when> <time> <message...>' into a timezone-aware datetime and message.

    Supported forms:
      - in 10m Standup meeting
      - in 10 minutes Standup meeting
      - in 1h 30m Deploy release
      - at 14:30 Daily Sync  (rolls to tomorrow if 14:30 already passed today)
      - at 2:30pm Daily Sync
      - at 2026-12-25 09:00 Holiday check
      - tomorrow at 09:00 Morning standup
      - tomorrow 9am Morning standup
      - 2026-12-25 09:00 Holiday check
    """
    tokens = raw_text.strip().split()
    if not tokens:
        raise ValueError("Missing schedule time. Try `in 10m Standup` or `at 14:30 Standup`.")

    tzinfo = resolve_timezone(tz)
    current = (now or datetime.now(tzinfo)).astimezone(tzinfo)
    head = tokens[0].lower()

    if head == "in":
        delta_seconds, next_idx = _consume_duration_tokens(tokens, 1)
        if next_idx == 1 or delta_seconds <= 0:
            raise ValueError("Missing duration after `in`. Example: `in 10m Standup`.")
        run_at = current + timedelta(seconds=delta_seconds)
        rest = tokens[next_idx:]

    elif head == "at":
        if len(tokens) < 2:
            raise ValueError("Missing time after `at`. Example: `at 14:30 Standup`.")
        if _DATE_RE.match(tokens[1]):
            if len(tokens) < 3:
                raise ValueError("Missing `HH:MM` after date. Example: `at 2026-12-25 09:00 Call`.")
            base_date = _parse_date(tokens[1])
            hour, minute = _parse_time_token(tokens[2])
            run_at = datetime(base_date.year, base_date.month, base_date.day, hour, minute, tzinfo=tzinfo)
            rest = tokens[3:]
        else:
            hour, minute = _parse_time_token(tokens[1])
            run_at = current.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if run_at <= current:
                run_at += timedelta(days=1)
            rest = tokens[2:]

    elif head == "tomorrow":
        idx = 2 if len(tokens) > 1 and tokens[1].lower() == "at" else 1
        if idx >= len(tokens):
            raise ValueError("Missing time after `tomorrow`. Example: `tomorrow at 09:00 Standup`.")
        hour, minute = _parse_time_token(tokens[idx])
        tomorrow = current + timedelta(days=1)
        run_at = tomorrow.replace(hour=hour, minute=minute, second=0, microsecond=0)
        rest = tokens[idx + 1:]

    elif _DATE_RE.match(tokens[0]):
        if len(tokens) < 2:
            raise ValueError("Missing time after date. Example: `2026-12-25 09:00 Event`.")
        base_date = _parse_date(tokens[0])
        hour, minute = _parse_time_token(tokens[1])
        run_at = datetime(base_date.year, base_date.month, base_date.day, hour, minute, tzinfo=tzinfo)
        rest = tokens[2:]

    else:
        raise ValueError(
            "Invalid schedule format. Use `in <duration>`, `at <time>`, or `tomorrow [at] <time>`."
        )

    if run_at <= current:
        raise ValueError("Scheduled time must be in the future.")

    message = " ".join(rest).strip()
    if require_message and not message:
        raise ValueError("Please include a notification title/message after the time.")

    return ParsedSchedule(run_at=run_at, message=message)


def parse_patient_and_schedule(
    raw_text: str,
    tz: str | None = None,
    now: datetime | None = None,
) -> tuple[str, datetime]:
    """Split '<patient name> <in/at/tomorrow/YYYY-MM-DD ...>' cleanly.

    Supports quoted patient names (e.g. '"Pat in Room 2" in 10m') and scans
    unquoted inputs right-to-left so words like 'in' or 'at' inside names work.
    """
    stripped = raw_text.strip()
    if not stripped:
        raise ValueError("Provide a patient and a time, e.g. `Alex in 15m` or `Alex at 14:30`.")

    if stripped[0] in {'"', "'"}:
        quote = stripped[0]
        end_idx = stripped.find(quote, 1)
        if end_idx == -1:
            raise ValueError("Unclosed quote in patient name.")
        patient = stripped[1:end_idx].strip()
        schedule_part = stripped[end_idx + 1:].strip()
        if not patient:
            raise ValueError("Patient name cannot be empty.")
        if not schedule_part:
            raise ValueError("Missing schedule time after patient name.")
        parsed = parse_schedule_input(schedule_part, tz=tz, now=now, require_message=False)
        if parsed.message:
            raise ValueError(f"Unexpected extra text after time: `{parsed.message}`")
        return patient, parsed.run_at

    tokens = stripped.split()
    if len(tokens) < 2:
        raise ValueError("Provide a patient and a time, e.g. `Alex in 15m` or `Alex at 14:30`.")

    last_error: ValueError | None = None
    for idx in range(len(tokens) - 1, 0, -1):
        low = tokens[idx].lower()
        if low not in {"in", "at", "tomorrow"} and not _DATE_RE.match(tokens[idx]):
            continue
        patient = " ".join(tokens[:idx]).strip()
        schedule_part = " ".join(tokens[idx:])
        try:
            parsed = parse_schedule_input(schedule_part, tz=tz, now=now, require_message=False)
        except ValueError as exc:
            last_error = exc
            continue
        if parsed.message:
            last_error = ValueError(f"Unexpected extra text after time: `{parsed.message}`")
            continue
        if patient:
            return patient, parsed.run_at

    if last_error is not None:
        raise last_error
    raise ValueError("Missing time keyword (`in`, `at`, `tomorrow`, or `YYYY-MM-DD`).")


def discord_timestamp(dt: datetime) -> str:
    """Format a datetime as Discord full + relative timestamp tags."""
    epoch = int(dt.timestamp())
    return f"<t:{epoch}:F> (<t:{epoch}:R>)"
