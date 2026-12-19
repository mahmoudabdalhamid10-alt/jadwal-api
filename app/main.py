"""The endpoints."""

import hashlib
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import codes, config, excel, extract, parse, quota, store
from .models import ExcelIn, Invoice, RedeemIn, TextIn

STATIC = Path(__file__).resolve().parent / "static"
PAGE = STATIC / "index.html"
SAMPLES = Path(__file__).resolve().parent.parent / "samples"

# Gemini can only receive these bundled synthetic files.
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
    description="Read invoice photos on your device. The API reads bundled sample photos and creates Excel from confirmed data.",
    version="2.0.0",
    lifespan=lifespan,
)


# the reader the page runs in the browser: tesseract.js and the rules ported to javascript
app.mount("/static", StaticFiles(directory=STATIC), name="static")


def _asset_version() -> str:
    """A short stamp of the files the page loads, so a deploy cannot be served from cache."""
    stamp = []
    for name in ("index.html", "parse.js", "vendor/tesseract.min.js", "vendor/worker.min.js"):
        try:
            info = (STATIC / name).stat()
            stamp.append(f"{name}:{int(info.st_mtime)}:{info.st_size}")
        except OSError:
            stamp.append(f"{name}:0")
    return hashlib.sha1("|".join(stamp).encode("utf-8")).hexdigest()[:8]


ASSET_VERSION = _asset_version()
# the page is built once, with the asset stamp in it
PAGE_HTML = (STATIC / "index.html").read_text(encoding="utf-8").replace("__V__", ASSET_VERSION)
# a page must never be served from cache: a deploy has to show up on an ordinary reload
NO_CACHE = {
    "Cache-Control": "no-cache, no-store, must-revalidate, max-age=0",
    "Pragma": "no-cache",
    "Expires": "0",
}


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
    return HTMLResponse(PAGE_HTML, headers=NO_CACHE)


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
    """The synthetic invoices that ship with the repo, for trying the page in one tap."""
    return {"samples": [{"id": key, "label": label} for key, (_, label) in DEMO_INVOICES.items()]}


@app.get("/api/samples/{sample}", tags=["product"])
def api_sample_image(sample: str):
    """The sample image itself, so the page can read it on the device like an upload."""
    if sample not in DEMO_INVOICES:
        raise HTTPException(status_code=404, detail="مفيش فاتورة تجريبية بالرقم ده.")
    path = SAMPLES / DEMO_INVOICES[sample][0]
    if not path.is_file():
        raise HTTPException(status_code=503, detail="الفاتورة التجريبية مش موجودة على السيرفر.")
    return FileResponse(path, media_type="image/png")


@app.post("/api/extract", tags=["product"])
def api_extract(
    request: Request,
    response: Response,
    sample: str | None = Form(None),
    file: UploadFile | None = File(None),
):
    """Read a bundled synthetic sample. Never run server OCR on uploaded photos."""
    if file is not None:
        raise HTTPException(status_code=400, detail="صور الفواتير بتتقري على جهازك بس. السيرفر بيقبل الفواتير التجريبية فقط.")
    if sample is None or sample not in DEMO_INVOICES:
        raise HTTPException(status_code=400, detail="اختار واحدة من الفواتير التجريبية اللي في الصفحة.")
    _throttle(request)
    path = SAMPLES / DEMO_INVOICES[sample][0]
    if not path.is_file():
        raise HTTPException(status_code=503, detail="الفاتورة التجريبية مش موجودة على السيرفر. جرّب تاني بعد شوية.")
    invoice = extract.read(path.read_bytes())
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
