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
    date: str | None = Field(None, description="Invoice date, YYYY-MM-DD")
    currency: str | None = Field(None, description="ISO code, for example EGP")
    subtotal: float | None = None
    tax: float | None = None
    total: float | None = None
    line_items: list[LineItem] = Field(default_factory=list)
    unread_fields: list[str] = Field(
        default_factory=list,
        description="Fields the rules could not find. They stay null above, we never fill them in.",
    )
    ocr_text: str | None = Field(
        None,
        description="The raw text we read, so you can see why a field came out the way it did",
    )


class TextIn(BaseModel):
    """Body for /extract/text."""

    text: str = Field(description="Invoice text, one line per row")
