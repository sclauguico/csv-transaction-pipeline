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

## How validation works

Each field has its own checker function in [`src/pipeline/validators.py`](src/pipeline/validators.py). A checker either returns the cleaned-up value or raises a `ValidationError` saying which field, which value, and why it was rejected. There are no silent fallbacks (no "if the date is bad, just use today") and no boolean return flags that the caller might forget to look at.

The loader in [`src/pipeline/loader.py`](src/pipeline/loader.py) runs every checker on a row before reporting, so an operator looking at the quarantine file sees all the problems with a row at once instead of fixing them one at a time across many passes.

Once a row has passed validation it becomes a `Transaction` ([`src/pipeline/models.py`](src/pipeline/models.py)), and the rest of the code can trust it. Validation happens once, at the front door.

## How errors are handled

There are two kinds of errors in [`src/pipeline/errors.py`](src/pipeline/errors.py), and they're kept separate on purpose:

- `ValidationError` is for one bad row. The pipeline catches it deliberately, writes the row to the quarantine file with a reason, and keeps going.
- `PipelineError` (and its subclasses `SchemaError`, `DuplicateKeyError`, `ConfigError`, `PipelineQualityError`) is for things the pipeline can't reasonably recover from. It is not caught in the middle of the run.

The command-line entry point in [`src/pipeline/cli.py`](src/pipeline/cli.py) catches each known error category and exits with a specific code. There is no `except Exception` swallowing everything. Anything unexpected crashes loudly with a stack trace, which is what you want for a scheduled job: a retry on an unknown failure is better than a quiet "success" with corrupt output.

When an error wraps an underlying one (for example, a date parser failure becomes a `ValidationError`), the original is preserved with `raise ... from exc` so the full chain is visible.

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
