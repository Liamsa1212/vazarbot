"""Google Calendar sync service using a Service Account JSON key."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from bot.bot_config import ISRAEL_TIMEZONE, BotConfig, bot_config

CALENDAR_SCOPES = ["https://www.googleapis.com/auth/calendar.events"]

APPOINTMENT_SUMMARY_TEMPLATES: dict[str, str] = {
    "doctor": "{patient} בתור לרופא",
    "paramedic": "{patient} בתור לחובש",
}


class GoogleCalendarError(RuntimeError):
    """Raised when syncing or deleting a Google Calendar event fails."""


@dataclass(frozen=True)
class CalendarEventResult:
    """Metadata returned after creating a Google Calendar event."""

    event_id: str
    summary: str
    html_link: str | None = None


def format_appointment_summary(role: str, patient: str) -> str:
    """Build the localized appointment summary string for Google Calendar."""
    template = APPOINTMENT_SUMMARY_TEMPLATES.get(role.strip().lower())
    if template:
        return template.format(patient=patient)
    return f"{patient} בתור ל{role}"


class CalendarLinkStore:
    """Persists job_id -> calendar_event_id links so !cancel can delete calendar events."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def _read_all(self) -> dict[str, str]:
        if not self.path.exists():
            return {}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return {str(k): str(v) for k, v in raw.items()}
        except (json.JSONDecodeError, OSError):
            pass
        return {}

    def _write_all(self, data: dict[str, str]) -> None:
        self.path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def link(self, job_id: str, event_id: str) -> None:
        data = self._read_all()
        data[job_id] = event_id
        self._write_all(data)

    def pop(self, job_id: str) -> str | None:
        data = self._read_all()
        event_id = data.pop(job_id, None)
        if event_id is not None:
            self._write_all(data)
        return event_id

    def pop_all(self) -> list[str]:
        data = self._read_all()
        event_ids = list(data.values())
        if data:
            self._write_all({})
        return event_ids


class GoogleCalendarService:
    """Headless Google Calendar client backed by Service Account credentials."""

    def __init__(
        self,
        config: BotConfig | None = None,
        client_factory: Callable[[str], Any] | None = None,
    ) -> None:
        self._config = config or bot_config
        self._client_factory = client_factory
        self._links = CalendarLinkStore(self._config.calendar_links_file)

    @property
    def links(self) -> CalendarLinkStore:
        return self._links

    def sdk_available(self) -> bool:
        """Return True if google-auth and google-api-python-client are installed."""
        if self._client_factory is not None:
            return True
        try:
            import google.oauth2.service_account  # noqa: F401
            import googleapiclient.discovery  # noqa: F401
            return True
        except ImportError:
            return False

    def credentials_exist(self) -> bool:
        return Path(self._config.calendar_credentials_path).is_file()

    def is_ready(self) -> bool:
        """Return True when Calendar sync is enabled, SDK is installed, and key file exists."""
        return (
            self._config.calendar_enabled
            and self.sdk_available()
            and self.credentials_exist()
        )

    def status_summary(self) -> dict[str, Any]:
        """Return diagnostic information for !calendar status."""
        return {
            "enabled": self._config.calendar_enabled,
            "sdk_available": self.sdk_available(),
            "credentials_path": self._config.calendar_credentials_path,
            "credentials_exist": self.credentials_exist(),
            "calendar_id": self._config.calendar_id,
            "event_minutes": self._config.calendar_event_minutes,
            "ready": self.is_ready(),
        }

    def _build_service(self) -> Any:
        if self._client_factory is not None:
            return self._client_factory(self._config.calendar_credentials_path)

        try:
            from google.oauth2 import service_account
            from googleapiclient.discovery import build
        except ImportError as exc:
            raise GoogleCalendarError(
                "Google Calendar libraries are not installed. Run `pip install -r requirements.txt`."
            ) from exc

        creds_path = Path(self._config.calendar_credentials_path)
        if not creds_path.is_file():
            raise GoogleCalendarError(
                f"Service account file not found at `{creds_path}`."
            )

        creds = service_account.Credentials.from_service_account_file(
            str(creds_path),
            scopes=CALENDAR_SCOPES,
        )
        return build("calendar", "v3", credentials=creds, cache_discovery=False)

    def _create_event_sync(
        self,
        summary: str,
        start_time: datetime,
        duration_minutes: int,
        description: str,
        tz: str | None,
    ) -> CalendarEventResult:
        service = self._build_service()
        end_time = start_time + timedelta(minutes=duration_minutes)

        start_body: dict[str, str] = {"dateTime": start_time.isoformat()}
        end_body: dict[str, str] = {"dateTime": end_time.isoformat()}
        if tz:
            start_body["timeZone"] = tz
            end_body["timeZone"] = tz

        event_body = {
            "summary": summary,
            "description": description,
            "start": start_body,
            "end": end_body,
        }

        try:
            created = (
                service.events()
                .insert(calendarId=self._config.calendar_id, body=event_body)
                .execute()
            )
        except Exception as exc:
            raise GoogleCalendarError(str(exc)) from exc

        return CalendarEventResult(
            event_id=str(created["id"]),
            summary=str(created.get("summary", summary)),
            html_link=created.get("htmlLink"),
        )

    def _delete_event_sync(self, event_id: str) -> bool:
        service = self._build_service()
        try:
            service.events().delete(
                calendarId=self._config.calendar_id,
                eventId=event_id,
            ).execute()
            return True
        except Exception as exc:
            status = getattr(getattr(exc, "resp", None), "status", None)
            if status in {404, 410}:
                return False
            raise GoogleCalendarError(str(exc)) from exc

    async def create_appointment_event(
        self,
        role: str,
        patient: str,
        start_time: datetime,
        *,
        job_id: str | None = None,
        author: str | None = None,
        tz: str | None = None,
    ) -> CalendarEventResult:
        """Create a Google Calendar event for an appointment and link it to job_id."""
        summary = format_appointment_summary(role, patient)
        details = [f"Appointment: {patient} ({role})"]
        if author:
            details.append(f"Scheduled by: {author}")
        if job_id:
            details.append(f"VazarApp Job ID: {job_id}")
        description = "\n".join(details)

        result = await asyncio.to_thread(
            self._create_event_sync,
            summary,
            start_time,
            self._config.calendar_event_minutes,
            description,
            tz or ISRAEL_TIMEZONE,
        )
        if job_id:
            self._links.link(job_id, result.event_id)
        return result

    async def delete_linked_event(self, job_id: str) -> bool:
        """Delete the Google Calendar event linked to job_id, if any."""
        event_id = self._links.pop(job_id)
        if not event_id or not self.is_ready():
            return False
        return await asyncio.to_thread(self._delete_event_sync, event_id)

    async def delete_all_linked_events(self) -> int:
        """Delete all Google Calendar events tracked in the local link store."""
        event_ids = self._links.pop_all()
        if not event_ids or not self.is_ready():
            return 0
        deleted = 0
        for event_id in event_ids:
            try:
                if await asyncio.to_thread(self._delete_event_sync, event_id):
                    deleted += 1
            except GoogleCalendarError:
                pass
        return deleted
