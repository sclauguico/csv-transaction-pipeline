# csv-transaction-pipeline

A small command-line tool that reads a CSV file of transactions, checks every row for problems, saves the good rows to one file, and writes the bad rows to a separate file with a note explaining what was wrong with each.

It's the kind of step you'd put in front of a database load, so that bad data never quietly makes it into a report.

## What it does, in one example

Given a CSV like this:

```
transaction_id,occurred_on,account_id,amount,currency,category,merchant_id
TXN-0000000000B1,2025-04-01,ACC-00010001,42.10,USD,groceries,MRC-000101
TXN-bad-id,2025-04-01,ACC-00010001,12.00,USD,dining,MRC-000202
TXN-0000000000B3,15/04/2025,ACC-00010002,120.00,USD,utilities,MRC-000303
```

The first row is fine and goes to `clean.csv`. The other two go to `quarantine.csv` with reasons:

```
source_line,reason
3,line 3: field 'transaction_id' = 'TXN-bad-id': expected format TXN-<12 hex chars>
4,line 4: field 'occurred_on' = '15/04/2025': expected YYYY-MM-DD
```

At the end you get a one-line summary:

```
read=7 written=2 rejected=5 reject_ratio=71.43%
```

## What gets checked

Every row has to pass these checks before it counts as good:

- **Transaction ID** is in the form `TXN-` followed by 12 hex characters.
- **Date** is `YYYY-MM-DD` and not in the future.
- **Account ID** is `ACC-` followed by 8 digits.
- **Merchant ID** is `MRC-` followed by 6 digits, or empty.
- **Amount** is a number, not zero, no more than two decimal places, and not absurdly large.
- **Currency** is one of `USD, EUR, GBP, PHP, SGD, JPY`.
- **Category** is one of `groceries, transport, utilities, dining, subscriptions, refund, transfer, other`.
- **Cross-field rule:** if the amount is negative, the category has to be `refund`.

A row that fails any of these goes to the quarantine file with a reason, and the rest of the file keeps processing.

## When the whole run stops

A few situations stop the run instead of just rejecting a row, because continuing would produce wrong results:

- The input file is missing or empty.
- The input is missing a required column.
- Two rows have the same transaction ID.
- More than a configurable percentage of rows (default 10%) failed.

Each of these exits with a different code, so a scheduler can react to them differently.

## Install

```bash
pip install -e ".[dev]"
```

## Use

```bash
# Clean input
txn-pipeline examples/transactions.csv \
    --clean-out out/clean.csv \
    --quarantine-out out/quarantine.csv

# Messy input. Allow up to 80% of rows to fail before giving up.
txn-pipeline examples/transactions_dirty.csv \
    --clean-out out/clean.csv \
    --quarantine-out out/quarantine.csv \
    --max-reject-ratio 0.8
```

## Project layout

```
src/pipeline/
    errors.py       custom exception types
    models.py       the Transaction dataclass
    validators.py   per-field rules
    loader.py       reads the CSV row by row
    pipeline.py     orchestrates the whole run
    cli.py          command-line entry point
tests/              pytest suite, 47 tests
examples/           a clean sample and a dirty sample
```

## Tests

```bash
pytest
```
