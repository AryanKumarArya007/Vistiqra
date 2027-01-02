"""One dispatcher per document service. MongoDB owns the durable work list."""

import asyncio
import logging
import os
import time

import httpx
import jwt

logger = logging.getLogger("uvicorn.error")


async def drive_jobs(wake):
    # The origin is configured by the operator, never supplied by an upload.
    url = os.getenv("WEB_ORIGIN", "http://localhost:3000").rstrip("/") + "/api/jobs"
    async with httpx.AsyncClient(timeout=295, trust_env=False) as client:
        delay = 1
        while True:
            try:
                await asyncio.wait_for(wake.wait(), timeout=delay)
            except asyncio.TimeoutError:
                pass
            wake.clear()
            token = jwt.encode(
                {"op": "dispatch", "chat": "0" * 24, "exp": int(time.time()) + 60},
                os.environ["SERVICE_SECRET"],
                algorithm="HS256",
            )
            try:
                response = await client.post(
                    url, headers={"Authorization": "Bearer " + token}
                )
                response.raise_for_status()
                # New submissions wake an idle loop immediately. Periodic recovery
                # also covers a lost notification or an expired server lease.
                state = response.json()
                delay = 1 if state["active"] else 120
                if state.get("immediate"):
                    delay = 0.01
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                logger.warning(
                    "Queue callback unavailable (%s), retrying", type(exc).__name__
                )
                delay = 10
