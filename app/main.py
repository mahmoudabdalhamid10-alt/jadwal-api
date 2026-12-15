"""The endpoints."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse

from . import ocr, parse, store
from .models import Invoice, InvoiceEdit, SavedInvoice, TextIn

PAGE = Path(__file__).resolve().parent / "static" / "index.html"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """The table is made here, so a fresh disk and an old one both work."""
    store.init()
    yield


app = FastAPI(
    title="Jadwal",
    description="Send an invoice image, get the fields back as JSON.",
    version="1.1.0",
    lifespan=lifespan,
)


def _read(data: bytes) -> str:
    """Image to text, with the same two answers as before when that cannot be done."""
    try:
        text = ocr.read_text(data)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Could not read that image. Send a JPG, PNG or WEBP.") from exc
    if not text.strip():
        raise HTTPException(status_code=422, detail="No text found in that image.")
    return text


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
    return parse.parse_invoice(_read(await file.read()))


@app.post("/extract/text", response_model=Invoice, tags=["extract"])
def extract_text(body: TextIn):
    """Run the same rules on text you already have. This is how the tests run."""
    return parse.parse_invoice(body.text)


@app.post("/invoices", response_model=SavedInvoice, status_code=201, tags=["invoices"])
async def create_invoice(file: UploadFile = File(..., description="JPG, PNG or WEBP photo or scan")):
    """Read the photo, keep the result, and send it back with the id it was saved under."""
    return store.save(parse.parse_invoice(_read(await file.read())))


@app.get("/invoices", response_model=list[SavedInvoice], tags=["invoices"])
def list_invoices():
    """Everything that was saved, newest first."""
    return store.list_all()


@app.get("/invoices/{invoice_id}", response_model=SavedInvoice, tags=["invoices"])
def get_invoice(invoice_id: int):
    """One saved invoice."""
    invoice = store.get(invoice_id)
    if invoice is None:
        raise HTTPException(status_code=404, detail="No invoice with that id.")
    return invoice


@app.put("/invoices/{invoice_id}", response_model=SavedInvoice, tags=["invoices"])
def edit_invoice(invoice_id: int, body: InvoiceEdit):
    """Change the fields a person would fix by hand. The OCR text stays as it was read."""
    invoice = store.update(invoice_id, body.model_dump(exclude_unset=True))
    if invoice is None:
        raise HTTPException(status_code=404, detail="No invoice with that id.")
    return invoice


@app.delete("/invoices/{invoice_id}", status_code=204, tags=["invoices"])
def delete_invoice(invoice_id: int):
    """Remove it. Nothing is kept."""
    if not store.delete(invoice_id):
        raise HTTPException(status_code=404, detail="No invoice with that id.")
    return Response(status_code=204)
