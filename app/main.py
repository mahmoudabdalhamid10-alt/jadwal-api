"""The endpoints."""

from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

from . import ocr, parse
from .models import Invoice, TextIn

PAGE = Path(__file__).resolve().parent / "static" / "index.html"

app = FastAPI(
    title="Jadwal",
    description="Send an invoice image, get the fields back as JSON.",
    version="1.0.0",
)


@app.get("/", include_in_schema=False)
def index():
    """The page a person uses: pick a photo, read the fields."""
    return FileResponse(PAGE, media_type="text/html")


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok"}


@app.post("/extract", response_model=Invoice, tags=["extract"])
async def extract(file: UploadFile = File(..., description="JPG, PNG or WEBP photo or scan")):
    """Read an invoice image and return its fields."""
    data = await file.read()
    try:
        text = ocr.read_text(data)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Could not read that image. Send a JPG, PNG or WEBP.") from exc
    if not text.strip():
        raise HTTPException(status_code=422, detail="No text found in that image.")
    return parse.parse_invoice(text)


@app.post("/extract/text", response_model=Invoice, tags=["extract"])
def extract_text(body: TextIn):
    """Run the same rules on text you already have. This is how the tests run."""
    return parse.parse_invoice(body.text)
