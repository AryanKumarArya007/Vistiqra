import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch


class DirectContext(TestCase):
    def test_small_chat_uses_all_pages_and_history_without_search(self):
        with patch.dict(os.environ, AI_API_KEY="offline"):
            from rag import pipeline
        with TemporaryDirectory() as tmp, patch.object(
            pipeline, "dense_index"
        ) as dense, patch.object(pipeline, "answer") as answer:
            path = Path(tmp) / "chunks.json"
            rows = [
                {
                    "page_content": "Page text " + str(n),
                    "metadata": {
                        "source_file": "a.pdf",
                        "start_page": n,
                        "stable_id": str(n),
                    },
                }
                for n in [1, 2]
            ]
            path.write_text(json.dumps(rows))
            kb = pipeline.KnowledgeBase(snapshot=path)
            answer.return_value = ("reply", "raw")
            result = kb.ask(
                "What follows?", [{"role": "user", "text": "Explain the example"}]
            )
            self.assertEqual(result["text"], "reply")
            self.assertEqual(
                [d.metadata["start_page"] for d in answer.call_args.args[1]], [1, 2]
            )
            self.assertEqual(answer.call_args.args[2][0].content, "Explain the example")
            kb.close()
            dense.assert_not_called()
            with patch.object(pipeline, "catalog", return_value=[object()]):
                pipeline.KnowledgeBase(snapshot=path)
            dense.assert_called_once()
            rows[0]["page_content"] = "long " * 1700
            path.write_text(json.dumps(rows))
            pipeline.KnowledgeBase(snapshot=path)
            self.assertEqual(dense.call_count, 2)
