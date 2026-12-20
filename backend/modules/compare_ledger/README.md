# compare_ledger

Kind `compare` (`contracts/compare.yaml`, PRD Task 15: Audit Ledger compare). Two ledgers in, four lists out: matched, only
in ledger 1, only in ledger 2, amount differs, plus warnings. Pure Python on JSON: no network, no disk, nothing from the
documents in logs or errors (`invalid_request` never echoes the body).

| File | Role |
|---|---|
| `app.py` | `create_app()`, routes `/health`, `/manifest`, `/compare`, error handlers |
| `service.py` | `compare()`, `parse_amount()`, `parse_date()`, `signed_amount()`: the matching rules (pure) |
| `schemas.py` | pydantic models of the request and the manifest |

## `POST /compare`

Request: `{"ledger_1": Ledger, "ledger_2": Ledger}`, `Ledger = {"period"?: {"from", "to"}, "rows": [Row]}` (the period is
ISO dates, `from` not after `to`), `Row = {"date": string, "amount"?, "debit"?, "credit"?, "narration"?}`. `amount`, `debit`
and `credit` are the text as printed or a JSON number. `amount` is signed; without it the amount is credit minus debit
(each column holds a magnitude: a `(40)` in `debit` is still a debit of 40). A bool, a list or a missing `date` is
`422 invalid_request`.

Answer: `{matched: [{ledger_1: Row, ledger_2: Row}], only_in_1: [Row], only_in_2: [Row], amount_differs: [{ledger_1, ledger_2}], warnings: [{code, message}]}`.
Rows come back exactly as given plus `date_iso` (`2026-04-07`, or `null`) and `amount_value` (the signed amount as a plain
decimal string such as `-980.50`, or `null`). Every list is in the order of its ledger, so the same input always gives the
same output. The core's frontend shape is built from these in `core/routes_compare.py`.

## Matching rules

1. **Key = date and amount.** Equal date AND equal amount is `matched`. Narration is shown and never part of this key
   (two parties word the same entry differently). Counted, not set-based: three rows of 500.00 on one day against two on the
   other make two pairs and one `only_in_1`. Which rows pair when several share a key: the most alike narrations first
   (difflib ratio of the normalised narrations, equal text = 1.0), then the earlier row, so the result is deterministic.
   A group of same-key rows bigger than 2,500 combinations (rows in 1 times rows in 2) pairs in ledger order instead
   (`SIMILARITY_LIMIT`).
2. **`amount_differs`**: rows left after step 1 with the same date and the same **non-empty** narration (NFC, case-folded,
   whitespace collapsed) but different amounts, paired in ledger order. An empty narration is no evidence of "the same
   entry", so rows without narrations never differ; they are only in one ledger.
3. **Everything else** is `only_in_1` / `only_in_2`.
4. **Unreadable means unmatched.** A row whose date or amount cannot be read with certainty is never matched and never
   differs; it appears in the only-in lists with its raw text, and one `unreadable_rows` warning gives a count (never the text).

### Amounts (exact `decimal.Decimal`, never float)

Read: Western and Indian grouping (`1,234,567.50`, `2,13,530.00`), no grouping, `.50`; negatives as `-980.50`, `(980.50)`,
`980.50-` and the Unicode minus; `Dr`/`Cr` before or after, with or without a dot and in any case (`Dr` is negative,
`Cr` positive: the sign a debit and a credit have in a `debit`/`credit` row); a leading `Rs.`, `INR` or the rupee sign;
surrounding or no-break spaces; Gujarati and Devanagari digits. JSON numbers are read through their shortest text, so
`0.1` is `0.1` and `0.1 + 0.2` computed by a caller (`0.30000000000000004`) is *not* `0.30`. Trailing zeros do not matter
(`500` = `500.00`).

Refused (unreadable, never guessed): a misplaced comma (`1,23,45`, `1,5`), two sign marks (`(500) Dr`, `-5 Cr`), an exponent,
`NaN`, 16 or more integer digits, more than 64 characters, anything with letters other than the markers above.
In `debit`/`credit`, `-`, an en or em dash and `nil` mean empty. Opposite sign conventions between two parties' books (one
party's debit is the other's credit) are **not** flipped: compare ledgers kept from the same side, or edit the sign first.

### Dates

Read: `dd/mm/yyyy`, `dd-mm-yyyy`, `dd.mm.yyyy` (day first, the Indian convention), the same with a two-digit year (read as
20yy), `dd-Mon-yyyy`, `7 April 2026`, `7 Apr, 2026`, ISO `yyyy-mm-dd` or `yyyy/mm/dd`, a trailing time (`10:35`, `10:35 pm`),
Gujarati and Devanagari digits. Refused: a date with no year (`28 Apr`), month 13 or an impossible day (`04/13/2026` is not
silently re-read as mm/dd; `31/02/2026`), years before 1900 or after 2100, any other shape.

### Period warning

At most one `period_mismatch` warning; its message lists the reasons (counts and kinds, never content):

- both ledgers declare a period and they **do not overlap**, or **start or end more than 3 days apart**
  (`PERIOD_TOLERANCE_DAYS`: statements differ by a few days at the edges); or
- a readable row date lies **more than 3 days outside its own ledger's declared period** (so a May ledger labelled April warns).

A ledger without a declared period is not judged on it; the module does not guess a period from the rows.

## Errors (all `retryable: false`, 422)

| Code | When |
|---|---|
| `invalid_request` | the body does not match the contract (never echoed back) |
| `too_many_rows` | more than 20,000 rows in one ledger (`MAX_ROWS`) |

## Run and test (from `backend/`)

```
uvicorn --factory modules.compare_ledger.app:create_app --host 127.0.0.1 --port 8105
python -m pytest contracts/tests --base-url http://127.0.0.1:8105 --kind compare
python -m pytest modules/compare_ledger/tests
```

Register it in the core's `modules.yaml` as `compare: http://127.0.0.1:8105` (see `core/README.md`, "Ledger compare").
The contract suite's expectations (`narration` present on the rows that must `amount_differs`) follow rule 2.
