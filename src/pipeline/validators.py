"""Field-level validators.

Each validator either returns the parsed value or raises
ValidationError with a specific reason. Validators do not catch
unrelated exceptions and do not return sentinel values like None or
False to indicate failure; the caller relies on the exception to
distinguish success from failure.
"""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Iterable

from .errors import ValidationError

# ISO 4217 alphabetic codes the business actually settles in. Anything
# else is rejected at the boundary rather than passed through and
# discovered later in the warehouse.
ALLOWED_CURRENCIES = frozenset({"USD", "EUR", "GBP", "PHP", "SGD", "JPY"})

ALLOWED_CATEGORIES = frozenset(
    {
        "groceries",
        "transport",
        "utilities",
        "dining",
        "subscriptions",
        "refund",
        "transfer",
        "other",
    }
)

_TXN_ID_RE = re.compile(r"^TXN-[0-9A-F]{12}$")
_ACCOUNT_ID_RE = re.compile(r"^ACC-\d{8}$")
_MERCHANT_ID_RE = re.compile(r"^MRC-\d{6}$")

# Sanity bound. A single transaction over this likely indicates a
# decimal-place error upstream; we'd rather quarantine than load.
MAX_ABS_AMOUNT = Decimal("1000000.00")


def _require(value: object, field: str) -> str:
    if value is None:
        raise ValidationError(field, value, "missing")
    text = str(value).strip()
    if not text:
        raise ValidationError(field, value, "empty")
    return text


def parse_transaction_id(raw: object) -> str:
    text = _require(raw, "transaction_id")
    if not _TXN_ID_RE.match(text):
        raise ValidationError(
            "transaction_id", raw, "expected format TXN-<12 hex chars>"
        )
    return text


def parse_account_id(raw: object) -> str:
    text = _require(raw, "account_id")
    if not _ACCOUNT_ID_RE.match(text):
        raise ValidationError(
            "account_id", raw, "expected format ACC-<8 digits>"
        )
    return text


def parse_merchant_id(raw: object) -> str:
    # Optional. Empty/None is allowed and represented as "".
    if raw is None:
        return ""
    text = str(raw).strip()
    if text == "":
        return ""
    if not _MERCHANT_ID_RE.match(text):
        raise ValidationError(
            "merchant_id", raw, "expected format MRC-<6 digits> or empty"
        )
    return text


def parse_date(raw: object) -> date:
    text = _require(raw, "occurred_on")
    try:
        parsed = datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError as exc:
        # Re-raise as a domain error with the original message attached
        # so the caller has both the field-level reason and the parser
        # detail without losing either.
        raise ValidationError(
            "occurred_on", raw, f"expected YYYY-MM-DD ({exc})"
        ) from exc
    if parsed > date.today():
        raise ValidationError("occurred_on", raw, "date is in the future")
    return parsed


def parse_amount(raw: object) -> Decimal:
    text = _require(raw, "amount")
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise ValidationError(
            "amount", raw, "not a valid decimal"
        ) from exc
    if value == 0:
        raise ValidationError("amount", raw, "must be non-zero")
    if abs(value) > MAX_ABS_AMOUNT:
        raise ValidationError(
            "amount",
            raw,
            f"absolute value exceeds {MAX_ABS_AMOUNT}",
        )
    # Reject sub-cent precision; loading these into a money column
    # would either truncate silently or fail the warehouse insert.
    if value.as_tuple().exponent < -2:
        raise ValidationError(
            "amount", raw, "more than two decimal places"
        )
    return value


def parse_currency(raw: object) -> str:
    text = _require(raw, "currency").upper()
    if text not in ALLOWED_CURRENCIES:
        raise ValidationError(
            "currency",
            raw,
            f"not in allowed set ({', '.join(sorted(ALLOWED_CURRENCIES))})",
        )
    return text


def parse_category(raw: object) -> str:
    text = _require(raw, "category").lower()
    if text not in ALLOWED_CATEGORIES:
        raise ValidationError(
            "category",
            raw,
            f"not in allowed set ({', '.join(sorted(ALLOWED_CATEGORIES))})",
        )
    return text


REQUIRED_COLUMNS: tuple = (
    "transaction_id",
    "occurred_on",
    "account_id",
    "amount",
    "currency",
    "category",
    "merchant_id",
)


def check_header(header: Iterable[str]) -> list[str]:
    """Return the header as a list after confirming all required
    columns are present. Extra columns are tolerated and ignored
    downstream; missing columns are fatal."""
    cols = [c.strip() for c in header]
    missing = [c for c in REQUIRED_COLUMNS if c not in cols]
    if missing:
        from .errors import SchemaError

        raise SchemaError(
            f"input is missing required columns: {', '.join(missing)}"
        )
    return cols
