import os, tempfile, time, hashlib, json
from pathlib import Path
from unittest.mock import patch, Mock
import unittest, jwt
from fastapi.testclient import TestClient
import main, storage
from worker import Worker, WorkerFailure, output_sink


class Processing(unittest.TestCase):
    def test_switch_keeps_model_process(self):
        worker = Worker()
        worker.ready = True
        worker.process = Mock()
        worker.pipe = Mock()
        worker.folder = Path("one")
        self.assertFalse(worker.start(Path("two")))
        worker.pipe.send.assert_called_once_with(("load", Path("two")))
        self.assertFalse(worker.ready)
        worker.process.terminate.assert_not_called()

    def test_provider_rejection_keeps_loaded_index(self):
        worker = Worker()
        worker.ready = True
        worker.process = Mock()
        worker.pipe = Mock()
        worker.pipe.recv.side_effect = [
            {"failure": "APIStatusError", "stage": "answer generation", "status": 413},
            {"text": "ok"},
        ]
        with self.assertRaises(WorkerFailure) as caught:
            worker.ask("first", [])
        self.assertEqual(caught.exception.status, 413)
        worker.process.terminate.assert_not_called()
        self.assertEqual(worker.ask("next", []), {"text": "ok"})

    def test_progress_outlives_old_timeout_and_keeps_worker(self):
        worker = Worker()
        worker.process = Mock()
        worker.folder = Path("one")
        worker.pipe = Mock()
        worker.pipe.poll.side_effect = [True, True, False, False, True, True]
        worker.pipe.recv.side_effect = [{"progress": "Page 2"}, {"ready": True}]
        worker.last_progress = 0
        with patch("worker.time.monotonic", return_value=310):
            self.assertFalse(worker.start(Path("one")))
            self.assertEqual(worker.status, "Page 2")
        with patch("worker.time.monotonic", return_value=650):
            self.assertFalse(worker.start(Path("two")))
            self.assertTrue(worker.start(Path("one")))
        worker.process.terminate.assert_not_called()

    def test_stalled_index_is_released(self):
        worker = Worker()
        worker.process = Mock()
        worker.folder = Path("one")
        worker.pipe = Mock()
        worker.pipe.poll.return_value = False
        with patch("worker.time.monotonic", return_value=500):
            with self.assertRaises(TimeoutError):
                worker.start(Path("one"))
        self.assertIsNone(worker.process)

    def test_preparing_never_generates_an_answer(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(
            main, "ROOT", Path(folder)
        ), patch.dict(
            os.environ, AI_API_KEY="test", SERVICE_SECRET="k" * 40
        ), patch.object(
            main, "worker"
        ) as worker, patch.object(
            main, "put"
        ) as persist:
            worker.start.side_effect = [False, True]
            worker.status = "private filename"
            payload = json.dumps({"files": [], "prepare_only": True}).encode()
            token = jwt.encode(
                dict(
                    chat="a" * 24,
                    op="ask",
                    exp=time.time() + 60,
                    bodyHash=hashlib.sha256(payload).hexdigest(),
                ),
                "k" * 40,
                algorithm="HS256",
            )

            def poll():
                return (
                    TestClient(main.app)
                    .post(
                        "/ask",
                        content=payload,
                        headers={"Authorization": "Bearer " + token},
                    )
                    .json()
                )

            self.assertEqual(
                poll(), {"pending": True, "progress": "Waiting for the document worker"}
            )
            persist.assert_not_called()
            self.assertEqual(poll(), {"ready": True})
            persist.assert_called_once()
            worker.ask.assert_not_called()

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
            payload = json.dumps({"files": []}).encode()
            token = jwt.encode(
                dict(
                    chat="a" * 24,
                    op="ask",
                    exp=time.time() + 60,
                    bodyHash=hashlib.sha256(payload).hexdigest(),
                ),
                "k" * 40,
                algorithm="HS256",
            )
            response = TestClient(main.app).post(
                "/ask", content=payload, headers={"Authorization": "Bearer " + token}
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
                        bytes=len(body),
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
