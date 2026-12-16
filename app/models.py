"""What the API returns."""

from pydantic import BaseModel, Field


class LineItem(BaseModel):
    """One row of the invoice table."""

    description: str = Field(description="Everything on the row before the numbers")
    quantity: float | None = None
    unit_price: float | None = None
    amount: float | None = None


class Invoice(BaseModel):
    """What we could read off the page. A null means we did not find it."""

    vendor: str | None = Field(None, description="Name printed at the top")
    invoice_number: str | None = Field(None, description="The number printed on the invoice")
    date: str | None = Field(None, description="Invoice date, YYYY-MM-DD")
    currency: str | None = Field(None, description="ISO code, for example EGP")
    subtotal: float | None = None
    tax: float | None = None
    total: float | None = None
    line_items: list[LineItem] = Field(default_factory=list)
    unread_fields: list[str] = Field(
        default_factory=list,
        description="Fields the reading could not find. They stay null above, we never fill them in.",
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="Arabic notes for the person checking the result: a number that is not in the text we read, a total that does not add up.",
    )
    engine: str = Field("ocr", description="gemini when the vision model read it, ocr when it fell back to tesseract")
    ocr_text: str | None = Field(
        None,
        description="The raw text we read, so you can see why a field came out the way it did",
    )

    def mark_unread(self) -> "Invoice":
        """Name the fields that are still empty. One rule, so a saved invoice says the same thing."""
        wanted = ("vendor", "invoice_number", "date", "currency", "subtotal", "tax", "total")
        self.unread_fields = [name for name in wanted if getattr(self, name) is None]
        if not self.line_items:
            self.unread_fields.append("line_items")
        return self


class SavedInvoice(Invoice):
    """An invoice we kept. ocr_text is the reading from the day it came in, edits never touch it."""

    id: int
    created_at: str = Field(description="When it was saved, UTC")
    updated_at: str = Field(description="When it was last edited, UTC")


class InvoiceEdit(BaseModel):
    """The fields a person corrects by hand. A field you leave out keeps its value, null clears it."""

    vendor: str | None = None
    invoice_number: str | None = None
    date: str | None = None
    currency: str | None = None
    subtotal: float | None = None
    tax: float | None = None
    total: float | None = None
    line_items: list[LineItem] | None = None


class ExcelIn(BaseModel):
    """The invoice as the person left it on the page, for the Excel file."""

    vendor: str | None = None
    invoice_number: str | None = None
    date: str | None = None
    currency: str | None = None
    subtotal: float | None = None
    tax: float | None = None
    total: float | None = None
    line_items: list[LineItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    ocr_text: str | None = None


class TextIn(BaseModel):
    """Body for /extract/text."""

    text: str = Field(description="Invoice text, one line per row")


class RedeemIn(BaseModel):
    """Body for /api/redeem."""

    code: str
