"""PaddleOCR 3 exposes lines as rec_texts instead of nested box tuples."""

from paddleocr import PaddleOCR

engine = PaddleOCR(use_angle_cls=True, lang="en")


def lines(path):
    return [line for page in engine.predict(path) for line in page["rec_texts"]]
