from pathlib import Path

import pytest

from pipeline.errors import SchemaError, ValidationError
from pipeline.loader import read_transactions
from pipeline.models import Transaction


HEADER = (
    "transaction_id,occurred_on,account_id,amount,currency,category,merchant_id"
)


def write_csv(tmp_path: Path, body: str, name: str = "in.csv") -> Path:
    p = tmp_path / name
    p.write_text(HEADER + "\n" + body, encoding="utf-8")
    return p


def test_happy_path(tmp_path):
    body = (
        "TXN-AAAAAAAAAAAA,2025-01-15,ACC-00000001,12.34,USD,groceries,MRC-000001\n"
        "TXN-BBBBBBBBBBBB,2025-01-16,ACC-00000001,-5.00,USD,refund,\n"
    )
    src = write_csv(tmp_path, body)
    rows = list(read_transactions(src))
    assert len(rows) == 2
    assert all(isinstance(item, Transaction) for _, item in rows)
    assert rows[1][1].merchant_id == ""


def test_missing_file_raises_filenotfound(tmp_path):
    with pytest.raises(FileNotFoundError):
        # Iterating triggers the generator body where the check lives.
        list(read_transactions(tmp_path / "nope.csv"))


def test_empty_file_raises_schema_error(tmp_path):
    p = tmp_path / "empty.csv"
    p.write_text("", encoding="utf-8")
    with pytest.raises(SchemaError):
        list(read_transactions(p))


def test_missing_column_raises_schema_error(tmp_path):
    bad_header = "transaction_id,occurred_on,account_id,amount,currency,category"
    p = tmp_path / "bad.csv"
    p.write_text(bad_header + "\n", encoding="utf-8")
    with pytest.raises(SchemaError):
        list(read_transactions(p))


def test_short_row_is_reported_not_crashed(tmp_path):
    body = "TXN-AAAAAAAAAAAA,2025-01-15,ACC-00000001\n"
    src = write_csv(tmp_path, body)
    rows = list(read_transactions(src))
    assert len(rows) == 1
    line, item = rows[0]
    assert isinstance(item, ValidationError)
    assert "expected at least" in item.reason
    assert line == 2


def test_blank_lines_are_skipped(tmp_path):
    body = (
        "TXN-AAAAAAAAAAAA,2025-01-15,ACC-00000001,12.34,USD,groceries,MRC-000001\n"
        "\n"
        "   \n"
        "TXN-BBBBBBBBBBBB,2025-01-16,ACC-00000001,-5.00,USD,refund,\n"
    )
    src = write_csv(tmp_path, body)
    rows = list(read_transactions(src))
    assert len(rows) == 2


def test_field_error_reports_correct_line(tmp_path):
    body = (
        "TXN-AAAAAAAAAAAA,2025-01-15,ACC-00000001,12.34,USD,groceries,MRC-000001\n"
        "TXN-BBBBBBBBBBBB,2025-01-16,ACC-00000001,12.34,ZZZ,groceries,\n"
    )
    src = write_csv(tmp_path, body)
    rows = list(read_transactions(src))
    assert isinstance(rows[1][1], ValidationError)
    assert rows[1][1].line == 3
    assert rows[1][1].field == "currency"


def test_multiple_field_errors_are_aggregated(tmp_path):
    body = "TXN-bad,not-a-date,ACC-1,0,ZZZ,bogus,MRC-1\n"
    src = write_csv(tmp_path, body)
    [(_, err)] = list(read_transactions(src))
    assert isinstance(err, ValidationError)
    # First error is whichever field comes first; the rest are
    # appended into the reason so an operator can fix them together.
    assert "also:" in err.reason


def test_cross_field_refund_rule(tmp_path):
    body = (
        "TXN-AAAAAAAAAAAA,2025-01-15,ACC-00000001,-12.34,USD,groceries,MRC-000001\n"
    )
    src = write_csv(tmp_path, body)
    [(_, err)] = list(read_transactions(src))
    assert isinstance(err, ValidationError)
    assert "refund" in err.reason
