from unittest import TestCase
from unittest.mock import Mock, patch

from rag.scheduler import VisionOutputLimit
from rag.vision_limit import IncompleteVision, describe


def result(text, reason="stop"):
    return Mock(choices=[Mock(message=Mock(content=text), finish_reason=reason)])


@patch("rag.vision_limit.event")
@patch("rag.vision_limit.completion")
class VisionLimits(TestCase):
    def test_original_request(self, call, event):
        call.return_value = result("page")
        self.assertEqual(describe(None, messages=[], max_tokens=2048), "page")
        call.assert_called_once_with(None, "analyze", messages=[], max_tokens=2048)

    def test_continue_after_exact_limit(self, call, event):
        call.side_effect = [
            VisionOutputLimit(1000),
            result("First ", "length"),
            result("second."),
        ]
        original = [{"role": "user", "content": "image and instructions"}]
        self.assertEqual(
            describe(None, messages=original, max_tokens=2048), "First second."
        )
        self.assertEqual(
            [x.kwargs["max_tokens"] for x in call.call_args_list], [2048, 1000, 1000]
        )
        self.assertEqual(call.call_args.kwargs["messages"][0], original[0])
        self.assertEqual(len(original), 1)

    def test_limit_during_continuation(self, call, event):
        call.side_effect = [
            result("abc", "length"),
            VisionOutputLimit(1000),
            result("def"),
        ]
        self.assertEqual(describe(None, messages=[], max_tokens=2048), "abcdef")
        self.assertEqual(call.call_args.kwargs["max_tokens"], 1000)

    def test_rejected_continuation_is_incomplete(self, call, event):
        call.side_effect = [
            VisionOutputLimit(1000),
            result("partial", "length"),
            ValueError(),
        ]
        with self.assertRaises(IncompleteVision):
            describe(None, messages=[], max_tokens=2048)

    def test_no_unapproved_limit(self, call, event):
        call.side_effect = VisionOutputLimit(500)
        with self.assertRaises(VisionOutputLimit):
            describe(None, messages=[], max_tokens=2048)
        call.assert_called_once()

    def test_incomplete_pages_fail_before_returning(self, call, event):
        for replies in [
            [result("")],
            [result("partial", "content_filter")],
            [result("repeat", "length"), result("repeat")],
            [result(str(i), "length") for i in range(4)],
        ]:
            call.side_effect = [VisionOutputLimit(1000), *replies]
            with self.assertRaises(IncompleteVision):
                describe(None, messages=[], max_tokens=2048)
