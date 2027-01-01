from unittest import TestCase
from unittest.mock import Mock
from rag.scheduler import (
    VisionDailyLimit,
    Scheduler,
    seconds,
    VisionOutputLimit,
    output_limit,
)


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

    def test_long_quota_reset_does_not_hold_worker(self):
        client = Mock()
        error = RuntimeError("Please try again in 2h4m10.5s.")
        error.status_code = 429
        client.chat.completions.with_raw_response.create.side_effect = error
        with self.assertRaises(RuntimeError):
            self.s.call(client, "vision")
        self.assertEqual(self.now, 0)

    def test_daily_budget_stops_long_wait(self):
        client = Mock()
        error = RuntimeError("tokens per day (TPD): Please try again in 10m58.8s.")
        error.status_code = 429
        client.chat.completions.with_raw_response.create.side_effect = error
        with self.assertRaises(VisionDailyLimit):
            self.s.call(client, "vision")
        self.assertEqual(self.now, 0)

    def test_output_ceiling_is_not_temporary_throttling(self):
        client = Mock()
        error = RuntimeError(
            "output tokens per minute (OTPM): Limit 1000, Requested 2048."
        )
        error.status_code = 429
        create = client.chat.completions.with_raw_response.create
        create.side_effect = error
        with self.assertRaises(VisionOutputLimit):
            self.s.call(client, "analyze")
        create.assert_called_once()
        self.assertEqual(self.now, 0)
        error.args = (
            "output tokens per minute (OTPM): Limit 1000, Used 800, Requested 500.",
        )
        self.assertIsNone(output_limit(error))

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

    def test_confirmed_output_limit_is_reused_only_for_the_same_model(self):
        client = Mock()
        error = RuntimeError("output tokens per minute: Limit 1000, Requested 2048.")
        error.status_code = 429
        raw = Mock(headers={})
        raw.parse.return_value.usage.total_tokens = 20
        create = client.chat.completions.with_raw_response.create
        create.side_effect = [error, raw, raw]
        with self.assertRaises(VisionOutputLimit):
            self.s.call(client, "analyze", model="a", max_tokens=2048)
        self.s.call(client, "analyze", model="a", max_tokens=2048)
        self.s.call(client, "analyze", model="b", max_tokens=2048)
        self.assertEqual(
            [c.kwargs["max_tokens"] for c in create.call_args_list], [2048, 1000, 2048]
        )
