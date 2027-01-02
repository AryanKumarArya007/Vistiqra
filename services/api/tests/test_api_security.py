"""Offline service-boundary tests. No model, user files or database needed."""

import hashlib
import os
import time
import unittest
from unittest.mock import patch

import jwt
from fastapi.testclient import TestClient

import main


class ServiceBoundary(unittest.TestCase):
    def setUp(self):
        self.key = "test-" * 8
        env = patch.dict(os.environ, SERVICE_SECRET=self.key, MAX_UPLOAD_BYTES="256")
        env.start()
        self.addCleanup(env.stop)
        self.client = TestClient(main.app)
        self.addCleanup(self.client.close)

    def headers(self, op, payload=b"{}", **fields):
        data = dict(
            op=op,
            chat="a" * 24,
            exp=int(time.time()) + 60,
            bodyHash=hashlib.sha256(payload).hexdigest(),
        )
        data.update(fields)
        return {
            "Authorization": "Bearer " + jwt.encode(data, self.key, algorithm="HS256")
        }

    def test_route_permissions(self):
        self.assertEqual(self.client.get("/health").json(), {"ok": True})
        self.assertEqual(self.client.get("/openapi.json").status_code, 404)
        routes = {r.path for r in main.app.routes if "POST" in r.methods}
        self.assertEqual(
            routes,
            {"/ask", "/demo", "/upload", "/detach", "/remove", "/preview", "/wake"},
        )
        for path in routes:
            op = path[1:]
            for headers in (
                {},
                self.headers("receipt"),
                self.headers(op, exp=1),
                self.headers(op, chat=None),
            ):
                with self.subTest(path=path):
                    self.assertEqual(
                        self.client.post(path, headers=headers).status_code, 401
                    )

    def test_payload_scope(self):
        with patch.object(main, "process_question") as process, patch.object(
            main, "remove_signed"
        ) as remove:
            for op in ("ask", "demo", "detach"):
                for body, status in [
                    (b"{}", 401),
                    (b"[]", 400),
                    (b"x" * (4 * 1024 * 1024 + 1), 413),
                ]:
                    signed = b"other" if status == 401 else body
                    response = self.client.post(
                        "/" + op, headers=self.headers(op, signed), content=body
                    )
                    self.assertEqual(response.status_code, status)
            process.assert_not_called()
            remove.assert_not_called()

    def test_upload_size_checked_before_processing(self):
        with patch.object(main, "save") as save:
            for size, status in [(257, 413), (3, 400), (1, 413)]:
                result = self.client.post(
                    "/upload", headers=self.headers("upload", bytes=size), content=b"ab"
                )
                self.assertEqual(result.status_code, status)
            save.assert_not_called()
