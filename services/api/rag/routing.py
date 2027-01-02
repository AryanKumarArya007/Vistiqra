"""Cheap scan screening followed by conservative local OCR validation."""

import numpy as np
from PIL import Image


def _ink(path):
    with Image.open(path) as image:
        image.thumbnail((1000, 1400))
        if "A" in image.getbands():
            background = Image.new("RGB", image.size, "white")
            background.paste(image, mask=image.getchannel("A"))
            image = background
        rgb = np.asarray(image.convert("RGB"))
        ink = np.asarray(image.convert("L")) < 190
        color = (rgb.max(axis=2) - rgb.min(axis=2)) > 45
        return ink, color


def scan_candidate(path):
    ink, color = _ink(path)
    if not 0.001 < ink.mean() < 0.25 or color.mean() > 0.015:
        return False
    # Long uninterrupted lines usually indicate grids, arrows or axes.
    if ink.mean(axis=0).max() > 0.60 or ink.mean(axis=1).max() > 0.85:
        return False
    # Paragraphs have whitespace between lines. Continuous strokes across a
    # large part of the image are more likely to be drawings than prose.
    gaps = np.flatnonzero(ink.mean(axis=1) < 0.003)
    longest = np.diff(np.r_[0, gaps, len(ink)]).max()
    return longest < max(80, len(ink) * 0.28)


def confident_prose(path, page):
    lines = page.get("rec_texts", [])
    boxes = page.get("rec_boxes", [])
    scores = page.get("rec_scores", [])
    if not lines or len(lines) != len(scores) or len(lines) != len(boxes):
        return False
    if min(scores) < 0.85 or np.mean(scores) < 0.95:
        return False
    # Reject short labels and layouts with parallel columns (tables, forms).
    if sum(len(t.split()) for t in lines) < max(6, 3 * len(lines)):
        return False
    with Image.open(path) as image:
        width, height = image.size
    ink, color = _ink(path)
    h, w = ink.shape
    total = ink.sum()
    previous = 0
    for left, top, right, bottom in sorted(boxes, key=lambda box: box[1]):
        if top < previous - (bottom - top) * 0.25:
            return False
        previous = bottom
        x0, x1 = max(0, int(left * w / width) - 2), int(right * w / width) + 3
        y0, y1 = max(0, int(top * h / height) - 2), int(bottom * h / height) + 3
        ink[y0:y1, x0:x1] = False
        color[y0:y1, x0:x1] = False
    # Unexplained marks outside text boxes may encode relationships.
    return bool(total and ink.sum() <= total * 0.015 and color.sum() <= total * 0.01)
