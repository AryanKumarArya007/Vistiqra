import os, tempfile, time, hashlib
from pathlib import Path
from unittest.mock import patch
import unittest, jwt
from fastapi.testclient import TestClient
import main, storage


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
