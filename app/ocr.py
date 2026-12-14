"""The only module that knows about images. Everything downstream is text."""

import io
import os

import pytesseract
from PIL import Image, ImageOps

# tesseract language packs, for example "eng" or "eng+ara"
LANG = os.getenv("OCR_LANG", "eng")


def read_text(data: bytes) -> str:
    """Return the text in an image, one line per row."""
    image = Image.open(io.BytesIO(data))
    image = ImageOps.exif_transpose(image).convert("L")
    if image.width < 1000:
        # small phone crops read badly, doubling the pixels helps tesseract
        image = image.resize((image.width * 2, image.height * 2))
    return pytesseract.image_to_string(image, lang=LANG)
