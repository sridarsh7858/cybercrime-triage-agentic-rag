"""Screenshot -> text with EasyOCR (local). C10 swaps this for Amazon Textract in the cloud.

The reader is created on first use (it loads a ~100 MB model), so importing
this module, or running tests, stays fast.
"""

from __future__ import annotations

import io

_reader = None


def _get_reader():
    global _reader
    if _reader is None:
        import easyocr
        _reader = easyocr.Reader(["en"], gpu=False, verbose=False)
    return _reader


def image_to_text(image_bytes: bytes) -> str:
    import numpy as np
    from PIL import Image
    try:
        image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"not a readable image: {e}") from e
    return " ".join(_get_reader().readtext(np.array(image), detail=0))
