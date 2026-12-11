"""Persistent configuration and Discord intents for VazarBot."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

import discord

DEFAULT_API_URL = "http://127.0.0.1:5000"
DEFAULT_CONFIG_FILE = Path("bot_config.json")
ISRAEL_TIMEZONE = "Asia/Jerusalem"


def _parse_bool(raw: str) -> bool:
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class BotConfig:
    """Bot configuration persisted to JSON with environment overrides."""

    prefix: str = "!"
    api_url: str = DEFAULT_API_URL
    api_key: str | None = None
    reply_unknown_command: bool = True
    calendar_enabled: bool = True
    calendar_credentials_path: str = "service_account.json"
    calendar_id: str = "primary"
    calendar_event_minutes: int = 30
    calendar_links_file: Path = Path("calendar_links.json")
    config_file: Path = DEFAULT_CONFIG_FILE

    def save(self) -> None:
        """Persist mutable settings to disk."""
        data = {
            "prefix": self.prefix,
            "api_url": self.api_url,
            "reply_unknown_command": self.reply_unknown_command,
            "calendar_enabled": self.calendar_enabled,
            "calendar_credentials_path": self.calendar_credentials_path,
            "calendar_id": self.calendar_id,
            "calendar_event_minutes": self.calendar_event_minutes,
        }
        self.config_file.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def load(self) -> None:
        """Load persisted settings if config_file exists, then apply env overrides."""
        if self.config_file.exists():
            try:
                raw = json.loads(self.config_file.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    if isinstance(raw.get("prefix"), str) and raw["prefix"].strip():
                        self.prefix = raw["prefix"].strip()
                    if isinstance(raw.get("api_url"), str) and raw["api_url"].strip():
                        self.api_url = raw["api_url"].strip().rstrip("/")
                    if isinstance(raw.get("reply_unknown_command"), bool):
                        self.reply_unknown_command = raw["reply_unknown_command"]
                    if isinstance(raw.get("calendar_enabled"), bool):
                        self.calendar_enabled = raw["calendar_enabled"]
                    if isinstance(raw.get("calendar_credentials_path"), str) and raw["calendar_credentials_path"].strip():
                        self.calendar_credentials_path = raw["calendar_credentials_path"].strip()
                    if isinstance(raw.get("calendar_id"), str) and raw["calendar_id"].strip():
                        self.calendar_id = raw["calendar_id"].strip()
                    if isinstance(raw.get("calendar_event_minutes"), int) and raw["calendar_event_minutes"] > 0:
                        self.calendar_event_minutes = raw["calendar_event_minutes"]
            except (json.JSONDecodeError, OSError):
                pass

        if env_prefix := os.getenv("BOT_PREFIX"):
            self.prefix = env_prefix.strip()
        if env_url := os.getenv("VAZARAPP_URL"):
            self.api_url = env_url.strip().rstrip("/")
        if env_key := os.getenv("VAZARAPP_API_KEY"):
            self.api_key = env_key.strip() or None
        if env_unknown := os.getenv("BOT_REPLY_UNKNOWN"):
            self.reply_unknown_command = _parse_bool(env_unknown)
        if env_cal_enabled := os.getenv("GOOGLE_CALENDAR_ENABLED"):
            self.calendar_enabled = _parse_bool(env_cal_enabled)
        if env_cal_creds := os.getenv("GOOGLE_CALENDAR_CREDENTIALS"):
            self.calendar_credentials_path = env_cal_creds.strip()
        if env_cal_id := os.getenv("GOOGLE_CALENDAR_ID"):
            self.calendar_id = env_cal_id.strip()
        if env_cal_mins := os.getenv("GOOGLE_CALENDAR_EVENT_MINUTES"):
            try:
                mins = int(env_cal_mins)
                if 5 <= mins <= 480:
                    self.calendar_event_minutes = mins
            except ValueError:
                pass

    def set_prefix(self, new_prefix: str) -> str:
        """Validate, update, and persist the command prefix."""
        cleaned = new_prefix.strip()
        if not cleaned or len(cleaned) > 5 or any(ch.isspace() for ch in cleaned):
            raise ValueError("Prefix must be 1-5 non-whitespace characters.")
        self.prefix = cleaned
        self.save()
        return self.prefix

    def set_reply_unknown_command(self, enabled: bool) -> bool:
        """Persist whether unknown !commands trigger a hint reply."""
        self.reply_unknown_command = bool(enabled)
        self.save()
        return self.reply_unknown_command

    def set_calendar_enabled(self, enabled: bool) -> bool:
        """Enable or disable Google Calendar appointment sync."""
        self.calendar_enabled = bool(enabled)
        self.save()
        return self.calendar_enabled

    def set_calendar_id(self, calendar_id: str) -> str:
        """Update and persist the target Google Calendar ID."""
        cleaned = calendar_id.strip()
        if not cleaned:
            raise ValueError("Calendar ID cannot be empty.")
        self.calendar_id = cleaned
        self.save()
        return self.calendar_id

    def set_calendar_duration(self, minutes: int) -> int:
        """Update and persist default Google Calendar event duration (5-480 min)."""
        if not (5 <= minutes <= 480):
            raise ValueError("Duration must be between 5 and 480 minutes.")
        self.calendar_event_minutes = minutes
        self.save()
        return self.calendar_event_minutes


bot_config = BotConfig()

INTENTS = discord.Intents.default()
INTENTS.message_content = True


def get_prefix(bot, _message) -> str:
    """Dynamic command prefix callback for discord.ext.commands.Bot."""
    cfg = getattr(bot, "config", bot_config)
    return cfg.prefix
