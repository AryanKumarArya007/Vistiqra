import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from rag.key_pool import KeyPool, PoolCoolingDown


class Failure(Exception):
    def __init__(self, status=429, delay=60, message="limited"):
        super().__init__(message)
        self.status_code = status
        self.response = SimpleNamespace(headers={"retry-after": str(delay)})


class FailoverTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.pool = KeyPool(["a", "b", "c"], lambda: self.now, self.advance)

    def advance(self, seconds):
        self.now += seconds

    def test_sticky_and_wrap(self):
        request = Mock(
            side_effect=[Failure(), Failure(), "ok", "ok", Failure(), "again"]
        )
        self.assertEqual(self.pool.call(request), "ok")
        self.advance(61)
        self.assertEqual(self.pool.call(request), "ok")
        self.assertEqual(self.pool.call(request), "again")
        self.assertEqual(request.call_args_list, [call(k) for k in "abccca"])

    def test_wait_for_earliest_reset(self):
        request = Mock(
            side_effect=[Failure(delay=30), Failure(delay=3), Failure(delay=10), "done"]
        )
        self.assertEqual(self.pool.call(request, max_wait=20), "done")
        self.assertEqual(self.now, 3)
        request.assert_called_with("b")

    def test_no_busy_loop(self):
        request = Mock(side_effect=Failure())
        with self.assertRaises(Failure):
            self.pool.call(request, max_wait=20)
        with self.assertRaises(PoolCoolingDown):
            self.pool.call(request, max_wait=20)
        self.assertEqual(request.call_count, 3)
        self.advance(60)
        self.assertEqual(self.pool.call(str), "a")

    def test_bad_key_and_request_errors(self):
        request = Mock(side_effect=[Failure(401), "ok"])
        self.assertEqual(self.pool.call(request), "ok")
        for error in (
            Failure(413),
            Failure(400),
            Failure(message="output tokens per minute: Limit 1000, Requested 2048"),
        ):
            request = Mock(side_effect=error)
            with self.assertRaises(Failure):
                self.pool.call(request)
            request.assert_called_once_with("b")

    def test_text_and_vision_requests_rotate_independently(self):
        with patch.dict(os.environ, AI_API_KEY="offline"):
            from rag import models
            from rag.scheduler import Scheduler
        text, vision = [Mock(), Mock()], [Mock(), Mock()]
        text[0].invoke.side_effect = Failure()
        text[1].invoke.return_value = "answer"
        vision[0].chat.completions.with_raw_response.create.side_effect = Failure()
        raw = vision[1].chat.completions.with_raw_response.create.return_value
        raw.headers = {}
        raw.parse.return_value = SimpleNamespace(usage=None)
        with patch.object(models, "text_pool", KeyPool(text)), patch.object(
            models, "vision_pool", KeyPool(vision)
        ), patch("rag.scheduler.event"), patch("rag.metrics.event"):
            self.assertEqual(models.llm.invoke("question"), "answer")
            self.assertEqual(models.vision_pool.current, 0)
            result = Scheduler(10).call(
                models.vision_request, "analyze", model="offline"
            )
            self.assertIs(result, raw.parse.return_value)
            self.assertEqual(models.vision_pool.current, 1)
