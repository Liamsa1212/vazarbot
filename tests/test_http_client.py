"""Integration tests for VazarApiClient using a local aiohttp test server."""

from __future__ import annotations

import asyncio
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

from aiohttp import web

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bot.bot_config import BotConfig  # noqa: E402
from util.http_client import ApiConnectionError, ApiResponseError, VazarApiClient  # noqa: E402


class HttpClientTests(unittest.TestCase):
    def test_api_client_success_auth_and_error_mapping(self) -> None:
        async def run_check() -> None:
            received_headers: list[str | None] = []

            async def health(request: web.Request) -> web.Response:
                received_headers.append(request.headers.get("X-API-Key"))
                return web.json_response({"status": "ok", "pending_jobs": 2})

            async def add_notification(request: web.Request) -> web.Response:
                body = await request.json()
                return web.json_response({"job_id": "abc12345", "name": body["title"]})

            async def cancel_job(request: web.Request) -> web.Response:
                if request.match_info["job_id"] == "missing":
                    return web.json_response({"detail": "Job not found"}, status=404)
                return web.json_response({"job_id": request.match_info["job_id"], "cancelled": True})

            async def list_timers(_request: web.Request) -> web.Response:
                return web.json_response([{"timer_id": "t1", "title": "Focus", "ends_at": "2026-12-11T15:00:00+00:00"}])

            app = web.Application()
            app.router.add_get("/health", health)
            app.router.add_post("/add_notification", add_notification)
            app.router.add_delete("/jobs/{job_id}", cancel_job)
            app.router.add_get("/timers", list_timers)

            runner = web.AppRunner(app)
            await runner.setup()
            site = web.TCPSite(runner, "127.0.0.1", 0)
            await site.start()
            port = site._server.sockets[0].getsockname()[1]

            cfg = BotConfig(api_url=f"http://127.0.0.1:{port}", api_key="secret123")
            client = VazarApiClient(config=cfg)
            try:
                res = await client.health()
                self.assertEqual(res["pending_jobs"], 2)
                self.assertEqual(received_headers[-1], "secret123")

                job = await client.add_notification(
                    "Standup",
                    datetime(2026, 12, 11, 15, 0, tzinfo=timezone.utc),
                    author="alice#0",
                )
                self.assertEqual(job["job_id"], "abc12345")

                timers = await client.list_timers()
                self.assertEqual(timers[0]["timer_id"], "t1")

                with self.assertRaises(ApiResponseError) as ctx:
                    await client.cancel_job("missing")
                self.assertEqual(ctx.exception.status, 404)
                self.assertIn("Job not found", str(ctx.exception))
            finally:
                await client.close()
                await runner.cleanup()

            # Connection error when server is down
            down_client = VazarApiClient(config=BotConfig(api_url=f"http://127.0.0.1:{port}"), timeout_seconds=1.0)
            try:
                with self.assertRaises(ApiConnectionError):
                    await down_client.health()
            finally:
                await down_client.close()

        asyncio.run(run_check())


if __name__ == "__main__":
    unittest.main()
