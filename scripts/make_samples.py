"""Draw the three sample invoices in samples/ as PNG files.

They are plain images built with Pillow, so anyone can open the script and
see exactly what is on the page. Run it from the repo root:

    python scripts/make_samples.py
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
SIZE = (1240, 900)
MARGIN = 80

NORMAL = ImageFont.truetype(str(FONT_DIR / "DejaVuSans.ttf"), 24)
SMALL = ImageFont.truetype(str(FONT_DIR / "DejaVuSans.ttf"), 20)
BOLD = ImageFont.truetype(str(FONT_DIR / "DejaVuSans-Bold.ttf"), 26)
TITLE = ImageFont.truetype(str(FONT_DIR / "DejaVuSans-Bold.ttf"), 40)


def page():
    image = Image.new("RGB", SIZE, "white")
    return image, ImageDraw.Draw(image)


def right(draw, x, y, text, font=NORMAL):
    draw.text((x - draw.textlength(text, font=font), y), text, font=font, fill="black")


def nile_textiles():
    image, draw = page()
    draw.text((MARGIN, 60), "NILE TEXTILES", font=TITLE, fill="black")
    draw.text((MARGIN, 120), "12 Corniche El Nil, Cairo", font=SMALL, fill="black")
    draw.text((MARGIN, 150), "Tax ID 512-345-678", font=SMALL, fill="black")

    draw.text((900, 60), "INVOICE", font=BOLD, fill="black")
    draw.text((900, 120), "Invoice No: NT-2291", font=SMALL, fill="black")
    draw.text((900, 150), "Date: 04/11/2026", font=SMALL, fill="black")

    draw.text((MARGIN, 220), "Bill to", font=BOLD, fill="black")
    draw.text((MARGIN, 255), "Delta Uniforms", font=SMALL, fill="black")
    draw.text((MARGIN, 285), "Nasr City, Cairo", font=SMALL, fill="black")

    draw.text((MARGIN, 350), "No", font=SMALL, fill="black")
    draw.text((MARGIN + 120, 350), "Description", font=SMALL, fill="black")
    draw.text((MARGIN + 640, 350), "Qty", font=SMALL, fill="black")
    draw.text((MARGIN + 780, 350), "Unit price", font=SMALL, fill="black")
    right(draw, MARGIN + 1060, 350, "Amount", SMALL)
    draw.line((MARGIN, 385, MARGIN + 1060, 385), fill="black", width=2)

    rows = [
        ("1", "Cotton shirt", "20", "45.00", "900.00"),
        ("2", "Cotton trousers", "10", "30.00", "300.00"),
        ("3", "Shipping", "1", "0.00", "0.00"),
    ]
    y = 405
    for no, description, qty, unit, amount in rows:
        draw.text((MARGIN, y), no, font=SMALL, fill="black")
        draw.text((MARGIN + 120, y), description, font=SMALL, fill="black")
        draw.text((MARGIN + 640, y), qty, font=SMALL, fill="black")
        draw.text((MARGIN + 780, y), unit, font=SMALL, fill="black")
        right(draw, MARGIN + 1060, y, amount, SMALL)
        y += 40

    draw.line((MARGIN + 560, y + 20, MARGIN + 1060, y + 20), fill="black", width=1)
    y += 40
    draw.text((MARGIN + 560, y), "Subtotal", font=NORMAL, fill="black")
    right(draw, MARGIN + 1060, y, "1,200.00 EGP", NORMAL)
    y += 45
    draw.text((MARGIN + 560, y), "VAT 14%", font=NORMAL, fill="black")
    right(draw, MARGIN + 1060, y, "168.00", NORMAL)
    y += 50
    draw.text((MARGIN + 560, y), "Total", font=BOLD, fill="black")
    right(draw, MARGIN + 1060, y, "1,368.00", BOLD)

    draw.text((MARGIN, 830), "Payment due within 30 days. Thank you.", font=SMALL, fill="black")
    return image


def samir_trading():
    image, draw = page()
    draw.text((MARGIN, 60), "Samir Trading Co.", font=TITLE, fill="black")
    draw.text((MARGIN, 120), "7 El Horreya Street, Alexandria", font=SMALL, fill="black")
    draw.text((MARGIN, 150), "Commercial register 2214", font=SMALL, fill="black")

    draw.text((MARGIN, 210), "TAX INVOICE", font=BOLD, fill="black")
    draw.text((MARGIN, 255), "Invoice date: 18 Nov 2026", font=SMALL, fill="black")
    draw.text((MARGIN, 285), "Our ref: ST-4471", font=SMALL, fill="black")

    draw.text((MARGIN, 350), "Description", font=SMALL, fill="black")
    draw.text((MARGIN + 640, 350), "Qty", font=SMALL, fill="black")
    draw.text((MARGIN + 780, 350), "Unit price", font=SMALL, fill="black")
    right(draw, MARGIN + 1060, 350, "Amount", SMALL)
    draw.line((MARGIN, 385, MARGIN + 1060, 385), fill="black", width=2)

    rows = [
        ("1", "Steel bolts M8", "500", "0.40", "200.00"),
        ("2", "Steel nuts M8", "500", "0.25", "125.00"),
        ("3", "Delivery to site", "1", "75.00", "75.00"),
    ]
    y = 405
    for no, description, qty, unit, amount in rows:
        draw.text((MARGIN, y), no, font=SMALL, fill="black")
        draw.text((MARGIN + 60, y), description, font=SMALL, fill="black")
        draw.text((MARGIN + 640, y), qty, font=SMALL, fill="black")
        draw.text((MARGIN + 780, y), unit, font=SMALL, fill="black")
        right(draw, MARGIN + 1060, y, amount, SMALL)
        y += 40

    draw.line((MARGIN + 560, y + 20, MARGIN + 1060, y + 20), fill="black", width=1)
    y += 40
    draw.text((MARGIN + 560, y), "Sub total", font=NORMAL, fill="black")
    right(draw, MARGIN + 1060, y, "USD 400.00", NORMAL)
    y += 45
    draw.text((MARGIN + 560, y), "Sales tax 5%", font=NORMAL, fill="black")
    right(draw, MARGIN + 1060, y, "20.00", NORMAL)
    y += 50
    draw.text((MARGIN + 560, y), "Amount due", font=BOLD, fill="black")
    right(draw, MARGIN + 1060, y, "USD 420.00", BOLD)

    draw.text((MARGIN, 830), "Bank transfer only. Quote our ref on the transfer.", font=SMALL, fill="black")
    return image


def delta_supplies():
    image, draw = page()
    draw.text((MARGIN, 60), "Delta Office Supplies", font=TITLE, fill="black")
    draw.text((MARGIN, 120), "Sohag, Egypt", font=SMALL, fill="black")

    draw.text((MARGIN, 190), "RECEIPT", font=BOLD, fill="black")
    draw.text((MARGIN, 235), "Date: 2026-12-02", font=SMALL, fill="black")

    draw.text((MARGIN, 300), "Description", font=SMALL, fill="black")
    draw.text((MARGIN + 640, 300), "Qty", font=SMALL, fill="black")
    draw.text((MARGIN + 780, 300), "Unit price", font=SMALL, fill="black")
    right(draw, MARGIN + 1060, 300, "Amount", SMALL)
    draw.line((MARGIN, 335, MARGIN + 1060, 335), fill="black", width=2)

    rows = [
        ("1", "Printer paper A4", "6", "30.00", "180.00"),
        ("2", "Ballpoint pens, box", "2", "35.00", "70.00"),
    ]
    y = 355
    for no, description, qty, unit, amount in rows:
        draw.text((MARGIN, y), no, font=SMALL, fill="black")
        draw.text((MARGIN + 60, y), description, font=SMALL, fill="black")
        draw.text((MARGIN + 640, y), qty, font=SMALL, fill="black")
        draw.text((MARGIN + 780, y), unit, font=SMALL, fill="black")
        right(draw, MARGIN + 1060, y, amount, SMALL)
        y += 40

    draw.line((MARGIN + 560, y + 20, MARGIN + 1060, y + 20), fill="black", width=1)
    y += 45
    draw.text((MARGIN + 560, y), "Total", font=BOLD, fill="black")
    right(draw, MARGIN + 1060, y, "250.00 EGP", BOLD)
    draw.text((MARGIN, 830), "No VAT on this receipt. Paid in cash.", font=SMALL, fill="black")
    return image


def main():
    out = Path(__file__).resolve().parent.parent / "samples"
    out.mkdir(exist_ok=True)
    for name, image in (
        ("invoice_nile_textiles", nile_textiles()),
        ("invoice_samir_trading", samir_trading()),
        ("receipt_delta_supplies", delta_supplies()),
    ):
        path = out / f"{name}.png"
        image.save(path, dpi=(200, 200))
        print(path)


if __name__ == "__main__":
    main()
