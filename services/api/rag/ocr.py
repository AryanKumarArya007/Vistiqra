from .metrics import timed

"""PaddleOCR 3 exposes lines as rec_texts instead of nested box tuples."""

from paddleocr import PaddleOCR
from threading import Lock
from PIL import Image

_lock = Lock()

# Paddle 3.3's oneDNN executor can reject the text detector's PIR attributes.
engine = PaddleOCR(
    use_textline_orientation=True,
    use_doc_unwarping=False,
    use_doc_orientation_classify=False,
    # Bound detection cost on 3x PDF renders. Recognition uses the original crops.
    text_det_limit_type="max",
    text_det_limit_side_len=1280,
    cpu_threads=4,
    lang="en",
    enable_mkldnn=False,
)


@timed("ocr")
def recognize(path, layout=None):
    with _lock:
        pages = list(engine.predict(path))
        result = [line for page in pages for line in page["rec_texts"]]
        # Keep the detected line positions from the existing OCR pass.
        if layout is not None and pages:
            try:
                layout.extend(_layout(pages[0], path))
            except (AttributeError, TypeError, ValueError, OSError):
                # Position data is optional for older OCR engines.
                pass
        return result, pages[0] if len(pages) == 1 else {}


def lines(path, layout=None):
    return recognize(path, layout)[0]


def _layout(page, path):
    boxes = page.get("rec_boxes")
    if boxes is not None:
        with Image.open(path) as image:
            width, height = image.size
        return [
            [
                text,
                100 * float(x) / width,
                100 * float(y) / height,
                100 * (float(right) - float(x)) / width,
                100 * (float(bottom) - float(y)) / height,
            ]
            for text, (x, y, right, bottom) in zip(page["rec_texts"], boxes)
        ]
    return []
