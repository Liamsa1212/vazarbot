"""Utility exports for VazarBot."""

from .embeds import (
    COLOR_ERROR,
    COLOR_INFO,
    COLOR_SUCCESS,
    COLOR_WARNING,
    error_embed,
    info_embed,
    make_embed,
    success_embed,
    warning_embed,
)
from .google_calendar import (
    CalendarEventResult,
    CalendarLinkStore,
    GoogleCalendarError,
    GoogleCalendarService,
    format_appointment_summary,
)
from .http_client import ApiConnectionError, ApiError, ApiResponseError, VazarApiClient, api_client
from .time_parse import (
    ParsedSchedule,
    discord_timestamp,
    extract_duration_prefix,
    format_duration,
    parse_duration,
    parse_patient_and_schedule,
    parse_schedule_input,
)

__all__ = [
    "ApiConnectionError",
    "ApiError",
    "ApiResponseError",
    "COLOR_ERROR",
    "COLOR_INFO",
    "COLOR_SUCCESS",
    "COLOR_WARNING",
    "CalendarEventResult",
    "CalendarLinkStore",
    "GoogleCalendarError",
    "GoogleCalendarService",
    "ParsedSchedule",
    "VazarApiClient",
    "api_client",
    "discord_timestamp",
    "error_embed",
    "extract_duration_prefix",
    "format_appointment_summary",
    "format_duration",
    "info_embed",
    "make_embed",
    "parse_duration",
    "parse_patient_and_schedule",
    "parse_schedule_input",
    "success_embed",
    "warning_embed",
]
