from datetime import date, timedelta
from decimal import Decimal

import pytest

from pipeline.errors import SchemaError, ValidationError
from pipeline.validators import (
    check_header,
    parse_account_id,
    parse_amount,
    parse_category,
    parse_currency,
    parse_date,
    parse_merchant_id,
    parse_transaction_id,
)


class TestTransactionId:
    def test_accepts_well_formed_id(self):
        assert parse_transaction_id("TXN-0123456789AB") == "TXN-0123456789AB"

    def test_strips_whitespace_before_validating(self):
        assert parse_transaction_id("  TXN-0123456789AB  ") == "TXN-0123456789AB"

    @pytest.mark.parametrize(
        "bad",
        [
            "",
            "   ",
            "TXN-0123",
            "txn-0123456789AB",
            "TXN-0123456789AG",  # G is not hex
            "FOO-0123456789AB",
            None,
        ],
    )
    def test_rejects_malformed(self, bad):
        with pytest.raises(ValidationError) as exc:
            parse_transaction_id(bad)
        assert exc.value.field == "transaction_id"


class TestAccountId:
    def test_accepts_well_formed(self):
        assert parse_account_id("ACC-00012345") == "ACC-00012345"

    @pytest.mark.parametrize("bad", ["ACC-1234", "acc-00012345", "ACC-XXXXYYYY"])
    def test_rejects_malformed(self, bad):
        with pytest.raises(ValidationError):
            parse_account_id(bad)


class TestMerchantId:
    def test_empty_is_allowed(self):
        assert parse_merchant_id("") == ""
        assert parse_merchant_id(None) == ""
        assert parse_merchant_id("   ") == ""

    def test_well_formed(self):
        assert parse_merchant_id("MRC-000001") == "MRC-000001"

    def test_rejects_wrong_shape(self):
        with pytest.raises(ValidationError):
            parse_merchant_id("MRC-12")


class TestDate:
    def test_iso_date(self):
        assert parse_date("2025-01-15") == date(2025, 1, 15)

    def test_rejects_non_iso(self):
        with pytest.raises(ValidationError):
            parse_date("15/01/2025")

    def test_rejects_future_date(self):
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        with pytest.raises(ValidationError) as exc:
            parse_date(tomorrow)
        assert "future" in exc.value.reason

    def test_preserves_original_parse_error_via_chain(self):
        with pytest.raises(ValidationError) as exc:
            parse_date("not-a-date")
        assert exc.value.__cause__ is not None


class TestAmount:
    def test_positive_decimal(self):
        assert parse_amount("12.34") == Decimal("12.34")

    def test_negative_decimal_allowed(self):
        # Refunds are negative; the category cross-check happens in the
        # loader, not in the field validator.
        assert parse_amount("-5.00") == Decimal("-5.00")

    def test_zero_is_rejected(self):
        with pytest.raises(ValidationError) as exc:
            parse_amount("0")
        assert "non-zero" in exc.value.reason

    def test_sub_cent_precision_is_rejected(self):
        with pytest.raises(ValidationError) as exc:
            parse_amount("1.234")
        assert "decimal places" in exc.value.reason

    def test_huge_amount_is_rejected(self):
        with pytest.raises(ValidationError):
            parse_amount("99999999.00")

    def test_garbage_is_rejected(self):
        with pytest.raises(ValidationError):
            parse_amount("twelve")


class TestCurrency:
    def test_known_currency(self):
        assert parse_currency("usd") == "USD"

    def test_unknown_currency(self):
        with pytest.raises(ValidationError):
            parse_currency("ZZZ")


class TestCategory:
    def test_known_category(self):
        assert parse_category("Groceries") == "groceries"

    def test_unknown_category(self):
        with pytest.raises(ValidationError):
            parse_category("crypto")


class TestHeader:
    def test_accepts_all_required_columns(self):
        header = [
            "transaction_id",
            "occurred_on",
            "account_id",
            "amount",
            "currency",
            "category",
            "merchant_id",
        ]
        assert check_header(header) == header

    def test_extra_columns_are_tolerated(self):
        header = [
            "transaction_id",
            "occurred_on",
            "account_id",
            "amount",
            "currency",
            "category",
            "merchant_id",
            "ingested_at",
        ]
        assert check_header(header) == header

    def test_missing_column_raises_schema_error(self):
        header = [
            "transaction_id",
            "occurred_on",
            "account_id",
            "amount",
            "currency",
            "category",
        ]
        with pytest.raises(SchemaError) as exc:
            check_header(header)
        assert "merchant_id" in str(exc.value)
