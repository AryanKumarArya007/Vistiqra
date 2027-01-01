import asyncio
import os
import unittest
from unittest.mock import AsyncMock, patch

import jwt

from jobs import drive_jobs


class Dispatcher(unittest.IsolatedAsyncioTestCase):
    async def test_wake_drives_signed_work_without_an_open_tab(self):
        wake = asyncio.Event()
        seen = asyncio.Event()

        async def post(url, headers):
            self.assertEqual(url, "http://localhost:3000/api/jobs")
            token = headers["Authorization"].removeprefix("Bearer ")
            payload = jwt.decode(token, "s" * 40, algorithms=["HS256"])
            self.assertEqual(payload["op"], "dispatch")
            self.assertEqual(payload["chat"], "0" * 24)
            self.assertNotIn("query", payload)
            seen.set()
            await asyncio.Event().wait()

        with patch.dict(
            os.environ, SERVICE_SECRET="s" * 40, WEB_ORIGIN="http://localhost:3000/"
        ), patch("jobs.httpx.AsyncClient") as factory:
            client = factory.return_value.__aenter__.return_value
            client.post = AsyncMock(side_effect=post)
            wake.set()
            task = asyncio.create_task(drive_jobs(wake))
            try:
                await asyncio.wait_for(seen.wait(), timeout=2)
            finally:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
            self.assertFalse(wake.is_set())
