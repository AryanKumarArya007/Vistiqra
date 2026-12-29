from .metrics import timed

"""PaddleOCR 3 exposes lines as rec_texts instead of nested box tuples."""

from paddleocr import PaddleOCR
from threading import Lock

_lock = Lock()

# Paddle 3.3's oneDNN executor can reject the text detector's PIR attributes.
engine = PaddleOCR(use_angle_cls=True, lang="en", enable_mkldnn=False)


@timed("ocr")
def lines(path):
    with _lock:
        return [line for page in engine.predict(path) for line in page["rec_texts"]]
