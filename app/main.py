"""The endpoints."""

import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from . import codes, config, excel, extract, parse, quota, store
from .models import ExcelIn, Invoice, RedeemIn, TextIn

PAGE = Path(__file__).resolve().parent / "static" / "index.html"
SAMPLES = Path(__file__).resolve().parent.parent / "samples"

# Real photos are paused. The free tier of the reading model may review what it is sent,
# and an invoice is someone's financial data, so the only images this build reads are the
# synthetic ones that ship with the repo.
DEMO_INVOICES = {
    "nile": ("invoice_nile_textiles.png", "فاتورة تجريبية — عربي"),
    "samir": ("invoice_samir_trading.png", "فاتورة تجريبية — عربي ٢"),
    "delta": ("receipt_delta_supplies.png", "إيصال تجريبي — إنجليزي"),
}

GONE = {
    "error": "gone",
    "message": "الخدمة دي اتقفلت. الموقع بيشتغل على الفواتير التجريبية بس دلوقتي.",
}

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


@app.get("/api/samples", tags=["product"])
def api_samples():
    """The synthetic invoices this build will read. Nothing else is accepted."""
    return {"samples": [{"id": key, "label": label} for key, (_, label) in DEMO_INVOICES.items()]}


@app.post("/api/extract", tags=["product"])
def api_extract(request: Request, response: Response, sample: str | None = Form(None)):
    """Read one of the bundled sample invoices. Real photos are refused on purpose."""
    if sample not in DEMO_INVOICES:
        # a photo posted here is refused before it is read or sent anywhere
        raise HTTPException(
            status_code=400,
            detail="بنقرأ الفواتير التجريبية بس دلوقتي. الفواتير الحقيقية موقوفة مؤقتًا.",
        )
    _throttle(request)
    path = SAMPLES / DEMO_INVOICES[sample][0]
    if not path.is_file():
        raise HTTPException(status_code=503, detail="الفاتورة التجريبية مش موجودة على السيرفر. جرّب تاني بعد شوية.")
    data = path.read_bytes()
    invoice = extract.read(data)
    state = _state(request)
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


# --- the v1 demo endpoints are closed ---------------------------------------
# /extract read any photo and sent it to the model, and /invoices kept readings and served
# them to anyone who asked. Neither may run while the reading path is a free-tier model.


@app.post("/extract", tags=["closed"])
def extract_closed():
    """Closed: it read any uploaded photo and sent it to the model."""
    return JSONResponse(status_code=410, content=GONE)


@app.post("/invoices", tags=["closed"])
@app.get("/invoices", tags=["closed"])
@app.get("/invoices/{invoice_id}", tags=["closed"])
@app.put("/invoices/{invoice_id}", tags=["closed"])
@app.delete("/invoices/{invoice_id}", tags=["closed"])
def invoices_closed(invoice_id: int | None = None):
    """Closed: it kept readings on the host and served them to anyone."""
    return JSONResponse(status_code=410, content=GONE)


@app.post("/extract/text", response_model=Invoice, tags=["extract"])
def extract_text(body: TextIn):
    """Run the same rules on text you already have. This is how the tests run."""
    return parse.parse_invoice(body.text)
