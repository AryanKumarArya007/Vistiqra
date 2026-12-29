from unittest import TestCase
from unittest.mock import Mock
from rag.scheduler import Scheduler, seconds


class Scheduling(TestCase):
    def setUp(self):
        self.now = 0

        def sleep(n):
            self.now += n

        self.s = Scheduler(2, lambda: self.now, sleep)

    def test_window(self):
        for _ in range(3):
            self.s.reserve("a")
        self.assertEqual(self.now, 60)

    def test_tokens(self):
        self.assertAlmostEqual(seconds("1m2.5s100ms"), 62.6)
        self.s.observe(
            "a",
            {"x-ratelimit-remaining-tokens": "5", "x-ratelimit-reset-tokens": "3s"},
            2000,
        )
        self.s.reserve("a")
        self.assertEqual(self.now, 3)

    def test_retry_after(self):
        client = Mock()
        raw = Mock(headers={})
        raw.parse.return_value.usage.total_tokens = 2
        error = RuntimeError()
        error.status_code = 429
        error.response = Mock(headers={"retry-after": "9"})
        client.chat.completions.with_raw_response.create.side_effect = [error, raw]
        self.s.call(client, "vision")
        self.assertAlmostEqual(self.now, 9.1)
