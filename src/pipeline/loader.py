"""CSV → Transaction loader.

Yields (line_number, Transaction) for valid rows and
(line_number, ValidationError) for rejected rows. The caller decides
how to handle each. We intentionally do not log or print here so
callers in tests, CLIs, or notebooks can route output as they see fit.
"""

import csv
from pathlib import Path
from typing import Iterator, Union

from .errors import SchemaError, ValidationError
from .models import Transaction
from .validators import (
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


def _build(row: dict, line: int) -> Transaction:
    """Validate a single row. Collects every field-level error so the
    caller sees all problems with a row, not just the first one. This
    matters for operators reviewing a quarantine file: fixing one
    column at a time across many passes wastes their day."""
    errors: list[ValidationError] = []

    def attempt(fn, key):
        try:
            return fn(row.get(key))
        except ValidationError as exc:
            exc.line = line
            errors.append(exc)
            return None

    txn_id = attempt(parse_transaction_id, "transaction_id")
    occurred = attempt(parse_date, "occurred_on")
    account = attempt(parse_account_id, "account_id")
    amount = attempt(parse_amount, "amount")
    currency = attempt(parse_currency, "currency")
    category = attempt(parse_category, "category")
    merchant = attempt(parse_merchant_id, "merchant_id")

    if errors:
        # Surface the first error but attach the rest so the
        # quarantine writer can render all of them.
        primary = errors[0]
        if len(errors) > 1:
            extra = "; ".join(str(e) for e in errors[1:])
            primary = ValidationError(
                field=None,
                value=None,
                reason=f"{primary} (also: {extra})",
                line=line,
            )
        raise primary

    # Cross-field rule: a refund must be in the "refund" category.
    # Anything else is either a miscategorisation or a sign error,
    # both of which silently distort spend reports.
    if amount < 0 and category != "refund":
        raise ValidationError(
            field=None,
            value=None,
            reason=(
                f"negative amount {amount} but category is "
                f"{category!r}, not 'refund'"
            ),
            line=line,
        )

    return Transaction(
        transaction_id=txn_id,
        occurred_on=occurred,
        account_id=account,
        amount=amount,
        currency=currency,
        category=category,
        merchant_id=merchant,
    )


def read_transactions(path: Path) -> Iterator[LoaderRow]:
    """Stream rows from a CSV. Raises SchemaError before yielding
    anything if the header is wrong. I/O errors propagate to the
    caller unchanged — we do not pretend to recover from a missing or
    unreadable file."""
    if not path.exists():
        # Use FileNotFoundError rather than wrapping. The caller can
        # tell the difference between "file missing" and "file is
        # garbage" without us inventing a new type for it.
        raise FileNotFoundError(path)

    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.reader(fh)
        try:
            header = next(reader)
        except StopIteration:
            raise SchemaError(f"{path} is empty") from None

        columns = check_header(header)

        # csv line numbering: header is line 1, first data row is 2.
        for line, raw in enumerate(reader, start=2):
            if not raw or all(cell.strip() == "" for cell in raw):
                # Skip fully-blank lines without complaining. A
                # trailing newline in an otherwise clean file should
                # not produce a quarantine entry.
                continue
            if len(raw) < len(columns):
                yield line, ValidationError(
                    field=None,
                    value=raw,
                    reason=(
                        f"row has {len(raw)} columns, expected at least "
                        f"{len(columns)}"
                    ),
                    line=line,
                )
                continue

            row = dict(zip(columns, raw))
            try:
                yield line, _build(row, line)
            except ValidationError as exc:
                yield line, exc
