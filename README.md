# csv-transaction-pipeline

A small program that reads a CSV file of bank-style transactions, checks every row for problems, saves the good ones, and writes the bad ones to a separate file with a reason for each.

I built it as a focused example of two things I take seriously in data work:

1. **Validating data properly** before doing anything with it.
2. **Handling errors on purpose**, instead of catching everything and hoping for the best.

## What it does, in one example

Give it a CSV like this:

```
transaction_id,occurred_on,account_id,amount,currency,category,merchant_id
TXN-0000000000B1,2025-04-01,ACC-00010001,42.10,USD,groceries,MRC-000101
TXN-bad-id,2025-04-01,ACC-00010001,12.00,USD,dining,MRC-000202
TXN-0000000000B3,15/04/2025,ACC-00010002,120.00,USD,utilities,MRC-000303
```

It will save the first row to `clean.csv` and send the other two to `quarantine.csv` with notes like:

```
source_line,reason
3,line 3: field 'transaction_id' = 'TXN-bad-id': expected format TXN-<12 hex chars>
4,line 4: field 'occurred_on' = '15/04/2025': expected YYYY-MM-DD
```

A real run prints a summary at the end:

```
read=7 written=2 rejected=5 reject_ratio=71.43%
```

## Where to look for the skills you asked about

If you're reviewing this for the role, these are the files that show the skills you mentioned. The relevant logic is small enough to read in a few minutes.

| You wanted to see... | It's here | What's in it |
| --- | --- | --- |
| Validating inputs properly | [`src/pipeline/validators.py`](src/pipeline/validators.py) | Every field has its own checker. IDs have to match a format. Amounts can't be zero, can't have more than two decimal places, can't be wildly large. Dates can't be in the future. Currencies and categories have to be on an allowed list. |
| Handling failures intentionally (not blindly catching them) | [`src/pipeline/errors.py`](src/pipeline/errors.py) and [`src/pipeline/cli.py`](src/pipeline/cli.py) | Two kinds of errors: row-level problems we recover from (one bad row doesn't stop the run), and pipeline-level problems we don't (a bad input file, duplicate IDs, or too many rejects all stop the run with a specific message). Nothing is silently swallowed. |
| Putting both ideas together | [`src/pipeline/loader.py`](src/pipeline/loader.py) and [`src/pipeline/pipeline.py`](src/pipeline/pipeline.py) | The loader collects every problem on a row before reporting it, so an operator can fix all of them at once. The pipeline writes good rows to one file, bad rows to another, and refuses to finish "successfully" if too much of the data is broken. |
| Proof it works | [`tests/`](tests/) | 47 tests covering both the cases that should pass and the cases that should fail. |

## A few choices I'd defend in a code review

**One bad row shouldn't break the whole run, but one wrong file should.** If a single row has a malformed date, it gets sent to the quarantine file with a reason. If the entire file is missing a required column, or if 80% of rows are broken, the pipeline stops. Loading 20% of yesterday's data is usually worse than loading none of it.

**Don't hide the original error.** When something fails, the message points at the exact field, the exact value, and the exact line in the source file. Nothing gets re-wrapped into a generic "something went wrong".

**Validate once, at the front door.** Once a row has passed validation, the rest of the code can trust it. No defensive re-checking later.

**Different errors get different exit codes.** A missing input file, a schema mismatch, a duplicate ID, and a too-high reject ratio all exit with distinct codes, so a scheduler can alert on them differently.

**Two transactions with the same ID stop the run.** Silently keeping one of them would produce numbers that look right but are wrong. Better to fail and let a human decide.

## Running it

```bash
pip install -e ".[dev]"

# Clean input, all rows pass
txn-pipeline examples/transactions.csv \
    --clean-out out/clean.csv \
    --quarantine-out out/quarantine.csv

# Messy input, several rows fail
txn-pipeline examples/transactions_dirty.csv \
    --clean-out out/clean.csv \
    --quarantine-out out/quarantine.csv \
    --max-reject-ratio 0.8
```

## Tests

```bash
pip install -e ".[dev]"
pytest
```
