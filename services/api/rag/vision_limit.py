"""Keep the original vision request unless the provider rejects its output cap."""

from .metrics import event
from .scheduler import VisionOutputLimit, completion, transient


class IncompleteVision(RuntimeError):
    pass


def _request_part(client, request):
    try:
        return completion(client, "analyze", **request)
    except VisionOutputLimit as exc:
        if exc.args != (1000,) or request.get("max_tokens") != 2048:
            raise
        request["max_tokens"] = 1000
        event("vision_reduced_output")
        return completion(client, "analyze", **request)


def describe(client, **request):
    parts = []
    for step in range(4):
        try:
            result = _request_part(client, request)
        except Exception as exc:
            # Never turn an interrupted continuation into an OCR cache hit.
            if transient(exc) or (not parts and request["max_tokens"] == 2048):
                raise
            raise IncompleteVision() from exc
        if not getattr(result, "choices", None):
            raise IncompleteVision()
        choice = result.choices[0]
        part = getattr(getattr(choice, "message", None), "content", None)
        if (
            not isinstance(part, str)
            or not part.strip()
            or part.strip() in [p.strip() for p in parts]
        ):
            raise IncompleteVision()
        parts.append(part)
        finish = getattr(choice, "finish_reason", None)
        if finish == "stop":
            return "".join(parts).strip()
        if finish != "length" or step == 3:
            raise IncompleteVision()
        # Each continuation still includes the original image and full task.
        request["messages"] = [
            *request["messages"],
            {"role": "assistant", "content": part},
            {
                "role": "user",
                "content": "Continue exactly where the previous response stopped. Finish all remaining parts of the original analysis. Do not repeat prior text or add a preamble.",
            },
        ]
        event("vision_continuation")
