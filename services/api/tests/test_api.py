import os, tempfile, time, hashlib
from pathlib import Path
from unittest.mock import patch
import unittest, jwt
from fastapi.testclient import TestClient
import main, storage
from worker import WorkerFailure, output_sink


class Processing(unittest.TestCase):
    def test_windows_worker_output(self):
        with output_sink() as sink:
            self.assertEqual(sink.encoding, "utf-8")
            print("Page 1: Text only → existing pipeline", file=sink)
            print("⚠ Citation in दस्तावेज़.pdf", file=sink)

    def test_index_failure_is_not_reported_as_quota(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(
            main, "ROOT", Path(folder)
        ), patch.dict(
            os.environ, AI_API_KEY="test", SERVICE_SECRET="k" * 40
        ), patch.object(
            main.worker,
            "start",
            side_effect=WorkerFailure("document indexing", "ValueError"),
        ):
            token = jwt.encode(
                dict(chat="a" * 24, op="ask", exp=time.time() + 60),
                "k" * 40,
                algorithm="HS256",
            )
            response = TestClient(main.app).post(
                "/ask", json={"files": []}, headers={"Authorization": "Bearer " + token}
            )
            self.assertEqual(response.status_code, 503)
            self.assertIn("document indexing", response.json()["detail"])
            self.assertNotIn("quota", response.json()["detail"])


class Upload(unittest.TestCase):
    def test_permissions(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(
            main, "ROOT", Path(folder)
        ), patch.object(storage, "ROOT", Path(folder)), patch.object(
            storage, "BUCKET", None
        ), patch.dict(
            os.environ, SERVICE_SECRET="k" * 40
        ):
            client = TestClient(main.app)

            def call(
                op="upload", name="file.txt", exp=100, path="/upload", chat="a" * 24
            ):
                body = b"example"
                token = jwt.encode(
                    dict(
                        chat=chat,
                        name=name,
                        op=op,
                        exp=time.time() + exp,
                        bytes=9,
                        pages=1,
                        digest=hashlib.sha256(body).hexdigest(),
                    ),
                    "k" * 40,
                    algorithm="HS256",
                )
                return client.post(
                    path, content=body, headers={"authorization": "Bearer " + token}
                )

            self.assertEqual(call("ask").status_code, 401)
            self.assertEqual(call(exp=-10).status_code, 401)
            self.assertEqual(call(name="../x.txt").status_code, 400)
            self.assertIn("receipt", call().json())
            self.assertEqual(call(chat="b" * 24).status_code, 200)
            self.assertEqual(call("remove", path="/remove").status_code, 200)
            self.assertFalse((Path(folder) / ("a" * 24)).exists())
            self.assertTrue((Path(folder) / ("b" * 24)).exists())
            self.assertEqual(call().status_code, 410)
