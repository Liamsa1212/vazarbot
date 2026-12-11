"""Async HTTP client for communicating with the VazarApp REST API."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import aiohttp

from bot.bot_config import BotConfig, bot_config


class ApiError(RuntimeError):
    """Base error raised when communicating with VazarApp."""


class ApiConnectionError(ApiError):
    """Raised when VazarApp is unreachable or times out."""


class ApiResponseError(ApiError):
    """Raised when VazarApp returns a non-2xx HTTP status."""

    def __init__(self, status: int, detail: str) -> None:
        self.status = status
        self.detail = detail
        super().__init__(f"VazarApp error ({status}): {detail}")


class VazarApiClient:
    """Reusable async client wrapping VazarApp endpoints."""

    def __init__(self, config: BotConfig | None = None, timeout_seconds: float = 5.0) -> None:
        self._config = config or bot_config
        self._timeout = aiohttp.ClientTimeout(total=timeout_seconds)
        self._session: aiohttp.ClientSession | None = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=self._timeout)
        return self._session

    async def close(self) -> None:
        """Close the underlying aiohttp session."""
        if self._session is not None and not self._session.closed:
            await self._session.close()
            self._session = None

    def _headers(self) -> dict[str, str]:
        if self._config.api_key:
            return {"X-API-Key": self._config.api_key}
        return {}

    async def _request(self, method: str, path: str, json_body: dict[str, Any] | None = None) -> Any:
        url = f"{self._config.api_url.rstrip('/')}{path}"
        session = await self._get_session()
        try:
            async with session.request(method, url, json=json_body, headers=self._headers()) as resp:
                raw_text = await resp.text()
                data: Any = None
                if raw_text:
                    try:
                        data = await resp.json(content_type=None)
                    except Exception:
                        data = raw_text

                if resp.status >= 400:
                    detail = data.get("detail", raw_text) if isinstance(data, dict) else raw_text
                    raise ApiResponseError(resp.status, str(detail))
                return data
        except (aiohttp.ClientError, TimeoutError) as exc:
            raise ApiConnectionError(
                f"Cannot reach VazarApp at `{self._config.api_url}`. Is it running?"
            ) from exc

    async def health(self) -> dict[str, Any]:
        return await self._request("GET", "/health")

    async def add_notification(
        self,
        title: str,
        run_at: datetime,
        tz: str | None = None,
        severity: str = "warning",
        subtitle: str | None = None,
        author: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "title": title,
            "time": run_at.isoformat(),
            "severity": severity,
        }
        if tz:
            payload["tz"] = tz
        if subtitle:
            payload["subtitle"] = subtitle
        if author:
            payload["author"] = author
        return await self._request("POST", "/add_notification", payload)

    async def list_jobs(self) -> list[dict[str, Any]]:
        data = await self._request("GET", "/list_jobs")
        return list(data) if isinstance(data, list) else []

    async def cancel_job(self, job_id: str) -> dict[str, Any]:
        return await self._request("DELETE", f"/jobs/{job_id}")

    async def clear_jobs(self) -> dict[str, Any]:
        return await self._request("DELETE", "/jobs")

    async def popup(
        self,
        msg: str,
        severity: str = "urgent",
        title: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"msg": msg, "severity": severity}
        if title:
            payload["title"] = title
        return await self._request("POST", "/popup_notification", payload)

    async def start_timer(
        self,
        title: str,
        duration_seconds: int,
        alert_on_complete: bool = True,
    ) -> dict[str, Any]:
        payload = {
            "title": title,
            "duration_seconds": duration_seconds,
            "alert_on_complete": alert_on_complete,
        }
        return await self._request("POST", "/timer", payload)

    async def list_timers(self) -> list[dict[str, Any]]:
        data = await self._request("GET", "/timers")
        return list(data) if isinstance(data, list) else []

    async def stop_timer(self, timer_id: str) -> dict[str, Any]:
        return await self._request("DELETE", f"/timers/{timer_id}")


api_client = VazarApiClient()
