"""The only module that knows about images. Everything downstream is text."""

import io
import os

import pytesseract
from PIL import Image, ImageOps

# tesseract language packs, for example "eng" or "eng+ara"
LANG = os.getenv("OCR_LANG", "eng")
# The free instance has a tenth of a CPU, and tesseract's time grows with the pixel count.
# A page read at 1100 px keeps the printed numbers and comes back in a fraction of the time.
MAX_SIDE = int(os.getenv("OCR_MAX_SIDE", "1100"))


def read_text(data: bytes) -> str:
    """Return the text in an image, one line per row."""
    image = Image.open(io.BytesIO(data))
    image = ImageOps.exif_transpose(image).convert("L")
    if max(image.size) > MAX_SIDE:
        scale = MAX_SIDE / max(image.size)
        image = image.resize((max(1, int(image.width * scale)), max(1, int(image.height * scale))), Image.LANCZOS)
    if image.width < 1000:
        # small phone crops read badly, doubling the pixels helps tesseract
        image = image.resize((image.width * 2, image.height * 2))
    return pytesseract.image_to_string(image, lang=LANG)
