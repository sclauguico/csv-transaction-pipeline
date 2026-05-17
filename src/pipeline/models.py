from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class Transaction:
    transaction_id: str
    occurred_on: date
    account_id: str
    amount: Decimal
    currency: str
    category: str
    merchant_id: str  # empty string when not provided

    def is_refund(self) -> bool:
        return self.amount < 0
