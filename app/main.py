"""The endpoints."""

import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from . import codes, config, excel, extract, parse, quota, store
from .models import ExcelIn, Invoice, InvoiceEdit, RedeemIn, SavedInvoice, TextIn

PAGE = Path(__file__).resolve().parent / "static" / "index.html"

# one photo per person per couple of seconds, and a ceiling per address per hour
_recent: dict[str, deque] = defaultdict(lambda: deque(maxlen=64))


@asynccontextmanager
async def lifespan(app: FastAPI):
    store.init()
    codes.init()
    yield


app = FastAPI(
    title="Jadwal",
    description="Send an invoice photo, get the fields back and an Excel file.",
    version="2.0.0",
    lifespan=lifespan,
)


def _paywall() -> dict:
    return {
        "free_limit": config.FREE_LIMIT,
        "price_per_page": config.PRICE_PER_PAGE,
        "bulk_pages": config.BULK_PAGES,
        "bulk_price": config.BULK_PRICE,
        "vodafone": config.VODAFONE_NUMBER,
        "instapay": config.INSTAPAY_NUMBER,
        "whatsapp": config.WHATSAPP_NUMBER,
    }


def _state(request: Request) -> dict:
    return quota.decode(request.cookies.get(quota.COOKIE)) or quota.blank()


def _remember(response: Response, state: dict) -> None:
    response.set_cookie(
        quota.COOKIE,
        quota.encode(state),
        max_age=config.COOKIE_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=config.COOKIE_SECURE,
    )


def _throttle(request: Request) -> None:
    address = request.client.host if request.client else "unknown"
    now = time.time()
    window = _recent[address]
    while window and now - window[0] > 3600:
        window.popleft()
    if len(window) >= config.RATE_PER_IP_HOUR:
        raise HTTPException(status_code=429, detail="محاولات كتير من الشبكة دي. جرّب بعد شوية.")
    window.append(now)


@app.get("/", include_in_schema=False)
def index():
    """The page a person uses: pick a photo, check the fields, take the Excel file."""
    return FileResponse(PAGE, media_type="text/html")


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok", "engine": "gemini" if config.GEMINI_API_KEY else "ocr"}


@app.get("/api/quota", tags=["product"])
def api_quota(request: Request, response: Response):
    """What this device has left, and what it costs when the free ones run out."""
    state = _state(request)
    _remember(response, state)
    return {"quota": quota.snapshot(state), "pay": _paywall()}


@app.post("/api/extract", tags=["product"])
async def api_extract(request: Request, response: Response, file: UploadFile = File(...)):
    """Read one photo. The first FREE_LIMIT are free, after that it needs credit."""
    state = _state(request)
    if not quota.can_use(state):
        return JSONResponse(
            status_code=402,
            content={
                "error": "quota",
                "message": "خلصت الفواتير المجانية. حوّل على فودافون كاش وخد كود تفعيل.",
                "quota": quota.snapshot(state),
                "pay": _paywall(),
            },
        )
    _throttle(request)
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="مفيش صورة وصلت. اختار صورة تاني.")
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="الصورة كبيرة أوي. صوّرها بجودة أقل.")
    invoice = extract.read(data)
    quota.consume(state)
    _remember(response, state)
    return {"invoice": invoice.model_dump(), "quota": quota.snapshot(state), "pay": _paywall()}


@app.post("/api/excel", tags=["product"])
def api_excel(body: ExcelIn):
    """The Excel file for the invoice as the person left it. Nothing is charged for this."""
    invoice = Invoice(
        vendor=body.vendor,
        invoice_number=body.invoice_number,
        date=body.date,
        currency=body.currency,
        subtotal=body.subtotal,
        tax=body.tax,
        total=body.total,
        line_items=body.line_items,
        warnings=body.warnings,
        ocr_text=body.ocr_text,
    )
    payload = excel.build(invoice)
    name = f"jadwal-{body.date or time.strftime('%Y-%m-%d')}.xlsx"
    return StreamingResponse(
        iter([payload]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@app.post("/api/redeem", tags=["product"])
def api_redeem(body: RedeemIn, request: Request, response: Response):
    """Put an activation code on this device."""
    state = _state(request)
    pages, reason = codes.redeem(body.code, state["d"])
    if pages is None:
        return JSONResponse(status_code=400, content={"error": "code", "message": reason})
    quota.grant(state, pages)
    _remember(response, state)
    return {"granted": pages, "quota": quota.snapshot(state), "pay": _paywall()}


# --- the open API that was here before the product, kept working ---------------


@app.post("/extract", response_model=Invoice, tags=["extract"])
async def extract_one(request: Request, file: UploadFile = File(..., description="JPG, PNG or WEBP photo or scan")):
    """Read an invoice image and return its fields. No quota, one address is throttled."""
    _throttle(request)
    return extract.read(await file.read())


@app.post("/extract/text", response_model=Invoice, tags=["extract"])
def extract_text(body: TextIn):
    """Run the same rules on text you already have. This is how the tests run."""
    return parse.parse_invoice(body.text)


@app.post("/invoices", response_model=SavedInvoice, status_code=201, tags=["invoices"])
async def create_invoice(request: Request, file: UploadFile = File(..., description="JPG, PNG or WEBP photo or scan")):
    """Read the photo, keep the result, and send it back with the id it was saved under."""
    _throttle(request)
    return store.save(extract.read(await file.read()))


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
