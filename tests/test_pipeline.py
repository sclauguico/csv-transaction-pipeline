from pathlib import Path

import pytest

from pipeline.errors import ConfigError, DuplicateKeyError
from pipeline.pipeline import PipelineQualityError, run


HEADER = (
    "transaction_id,occurred_on,account_id,amount,currency,category,merchant_id"
)


def write_source(tmp_path: Path, body: str) -> Path:
    p = tmp_path / "in.csv"
    p.write_text(HEADER + "\n" + body, encoding="utf-8")
    return p


def test_clean_input_writes_all_rows(tmp_path):
    body = (
        "TXN-AAAAAAAAAAAA,2025-01-15,ACC-00000001,12.34,USD,groceries,MRC-000001\n"
        "TXN-BBBBBBBBBBBB,2025-01-16,ACC-00000002,9.99,USD,dining,MRC-000002\n"
    )
    src = write_source(tmp_path, body)
    report = run(
        source=src,
        clean_out=tmp_path / "clean.csv",
        quarantine_out=tmp_path / "q.csv",
    )
    assert report.rows_read == 2
    assert report.rows_written == 2
    assert report.rows_rejected == 0
    assert (tmp_path / "clean.csv").read_text().count("\n") == 3  # header + 2


def test_mixed_input_splits_clean_and_quarantine(tmp_path):
    body = (
        "TXN-AAAAAAAAAAAA,2025-01-15,ACC-00000001,12.34,USD,groceries,MRC-000001\n"
        "TXN-bad,2025-01-15,ACC-00000001,12.34,USD,groceries,MRC-000001\n"
    )
    src = write_source(tmp_path, body)
    report = run(
        source=src,
        clean_out=tmp_path / "clean.csv",
        quarantine_out=tmp_path / "q.csv",
        max_reject_ratio=0.6,
    )
    assert report.rows_written == 1
    assert report.rows_rejected == 1

    q = (tmp_path / "q.csv").read_text().splitlines()
    assert q[0] == "source_line,reason"
    assert "3" in q[1]  # source line of the bad row


def test_duplicate_transaction_id_is_fatal(tmp_path):
    body = (
        "TXN-AAAAAAAAAAAA,2025-01-15,ACC-00000001,12.34,USD,groceries,MRC-000001\n"
        "TXN-AAAAAAAAAAAA,2025-01-16,ACC-00000002,5.00,USD,dining,\n"
    )
    src = write_source(tmp_path, body)
    with pytest.raises(DuplicateKeyError) as exc:
        run(
            source=src,
            clean_out=tmp_path / "clean.csv",
            quarantine_out=tmp_path / "q.csv",
        )
    assert exc.value.key == "TXN-AAAAAAAAAAAA"
    assert exc.value.first_line == 2
    assert exc.value.second_line == 3


def test_reject_ratio_threshold_raises(tmp_path):
    body = (
        "TXN-AAAAAAAAAAAA,2025-01-15,ACC-00000001,12.34,USD,groceries,MRC-000001\n"
        "TXN-bad-1,x,y,z,ZZZ,bogus,\n"
        "TXN-bad-2,x,y,z,ZZZ,bogus,\n"
    )
    src = write_source(tmp_path, body)
    with pytest.raises(PipelineQualityError) as exc:
        run(
            source=src,
            clean_out=tmp_path / "clean.csv",
            quarantine_out=tmp_path / "q.csv",
            max_reject_ratio=0.1,
        )
    assert exc.value.report.rows_rejected == 2
    # Partial outputs should still be on disk for the operator.
    assert (tmp_path / "clean.csv").exists()
    assert (tmp_path / "q.csv").exists()


def test_invalid_threshold_is_rejected(tmp_path):
    src = write_source(tmp_path, "")
    with pytest.raises(ConfigError):
        run(
            source=src,
            clean_out=tmp_path / "clean.csv",
            quarantine_out=tmp_path / "q.csv",
            max_reject_ratio=1.5,
        )
