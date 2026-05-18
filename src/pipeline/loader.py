import csv
from pathlib import Path
from typing import Iterator, Union

from .errors import SchemaError, ValidationError
from .models import Transaction
from .validators import (
    REQUIRED_COLUMNS,
    check_header,
    parse_account_id,
    parse_amount,
    parse_category,
    parse_currency,
    parse_date,
    parse_merchant_id,
    parse_transaction_id,
)

LoaderRow = Union[tuple[int, Transaction], tuple[int, ValidationError]]

_FIELD_PARSERS = (
    ("transaction_id", parse_transaction_id),
    ("occurred_on", parse_date),
    ("account_id", parse_account_id),
    ("amount", parse_amount),
    ("currency", parse_currency),
    ("category", parse_category),
    ("merchant_id", parse_merchant_id),
)


def _build(row: dict, line: int) -> Transaction:
    parsed: dict = {}
    errors: list[ValidationError] = []
    for key, parser in _FIELD_PARSERS:
        try:
            parsed[key] = parser(row.get(key))
        except ValidationError as exc:
            exc.line = line
            errors.append(exc)

    if errors:
        # Aggregate so an operator can fix every field in one pass.
        primary = errors[0]
        if len(errors) > 1:
            extra = "; ".join(str(e) for e in errors[1:])
            primary = ValidationError(None, None, f"{primary} (also: {extra})", line)
        raise primary

    if parsed["amount"] < 0 and parsed["category"] != "refund":
        raise ValidationError(
            None, None,
            f"negative amount {parsed['amount']} but category is "
            f"{parsed['category']!r}, not 'refund'",
            line,
        )

    return Transaction(**parsed)


def read_transactions(path: Path) -> Iterator[LoaderRow]:
    if not path.exists():
        raise FileNotFoundError(path)

    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.reader(fh)
        try:
            header = next(reader)
        except StopIteration:
            raise SchemaError(f"{path} is empty") from None

        columns = check_header(header)

        # Header is line 1; data starts at line 2.
        for line, raw in enumerate(reader, start=2):
            if not raw or all(cell.strip() == "" for cell in raw):
                continue
            if len(raw) < len(REQUIRED_COLUMNS):
                yield line, ValidationError(
                    None, raw,
                    f"row has {len(raw)} columns, expected at least {len(columns)}",
                    line,
                )
                continue

            try:
                yield line, _build(dict(zip(columns, raw)), line)
            except ValidationError as exc:
                yield line, exc
