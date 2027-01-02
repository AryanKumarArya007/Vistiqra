"""Run only independent page analyses concurrently. PDF handles stay on the caller."""

from collections import deque
from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from pathlib import Path


@dataclass(frozen=True)
class CroppedImage:
    png: bytes
    # Left, top, width and height as fractions of the displayed page.
    region: tuple[float, float, float, float]


def ordered_pages(pages, analyze, workers=2):
    """Items are (zero-based number, text, has_images, optional PNG bytes or CroppedImage)."""
    pending = deque()
    with TemporaryDirectory(prefix="pages-") as folder, ThreadPoolExecutor(
        max_workers=workers
    ) as pool:

        def finish():
            number, text, images, job, path = pending.popleft()
            result = job.result() if job else text
            if path:
                path.unlink()
            return number, text, images, result

        try:
            for number, text, images, png in pages:
                path = job = None
                if png is not None:
                    path = Path(folder) / f"page-{number}.png"
                    if isinstance(png, CroppedImage):
                        path.write_bytes(png.png)
                        job = pool.submit(analyze, str(path), region=png.region)
                    else:
                        path.write_bytes(png)
                        job = pool.submit(analyze, str(path))
                pending.append((number, text, images, job, path))
                if len(pending) >= workers:
                    yield finish()
            while pending:
                yield finish()
        finally:
            for _, _, _, job, _ in pending:
                if job:
                    job.cancel()
