# Mini MIS Dashboard

Links SAP invoices to Tally vouchers to bank lines, flags what does not fit, and writes the monthly MIS figures.

## Run it

    ./run --input <folder with the three CSVs> --output <folder>

Needs Python 3.10 or newer and nothing else. It writes `matches.csv`, `exceptions.csv`, `mis_summary.json` and the SQLite database `mis.db`. Running it again updates the same records and gives the same files.

Dashboard (Streamlit):

    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
    .venv/bin/streamlit run dashboard.py -- --output <folder>

Tests, and a score against the July key:

    MIS_DATA=<data folder> python3 -m unittest discover tests
    python3 tests/score_july.py <output folder> <data folder>

July agrees with the key on every link, exception and figure. The rules were written while looking at July, so this does not predict the October score.

## How matching works

`mis/reconcile.py` lists the steps in order. Rules run from surest to weakest and each sees only what is still unmatched. Every link stores its rule and a reason.

**1. Tally to bank** (`bank_matching.py`). This runs first, because the bank text often has the bill number that Tally is missing.

| Rule | What must agree |
| --- | --- |
| `same_cheque` | Cheque number, amount, party |
| `same_amount` | Amount, party, and bank date from 4 days before to 6 days after the voucher (45 days for cheques) |
| `combined` | One bank line equals several vouchers of one party, or is up to Rs 50 short because of a bank charge. Only one combination may fit |
| `amount_differs` | Same party and dates, amount off by up to Rs 200, or by a typing slip (digits swapped, or one wrong) |
| `wrong_direction` | Same party and amount, but a payment was entered as a receipt or the reverse |
| `journal` | A month-end journal covers that month's bank charges or interest. If the total is off, the fewest lines that explain the gap (up to 3) are left out |

**2. Duplicates** (`duplicates.py`). Payments typed twice are set aside so they cannot be matched to an invoice.

**3. TDS** (`tds.py`). Each party's rate is learned from its own payments, choosing among 0, 0.1, 1, 2, 5 and 10%. A party with no clear payment yet gets the usual rate of the other customers or vendors. No party's rate is hard-coded.

**4. SAP to Tally** (`invoice_matching.py`)

| Rule | What must agree |
| --- | --- |
| `bill_number` | The bill is named in the narration or bank text, and the amount after TDS agrees. A named part payment may be less |
| `party_and_amount` | No usable bill number: the party's open invoices (1 to 5 of them) add up to the payment, or two part payments add up to one invoice |

If several invoices fit, the one whose number looks most like the written one wins. If none is clearly closer, they are all listed as `review` and nothing is guessed.

**5. Leftovers** (`leftovers.py`). Any voucher or bank line still without a link becomes an exception.

**Party names** (`parties.py`) are compared word by word, allowing for cut-off words and for spaces in different places. If two parties score about the same, neither is chosen.

All limits are in `mis/settings.py`.

## Left out on purpose

I kept the rules to ones I could check against this data. These cases are not linked automatically:

- A bank line whose party name cannot be read. Matching on amount alone is risky.
- One voucher paid through several bank lines.
- A named bill where the amount does not agree.
- A part payment with a missing or wrong bill number, until a second part completes the invoice.

Each affected voucher or bank line appears in `exceptions.csv`.

## Assumptions

- An invoice is settled when linked vouchers dated by month end cover its amount after TDS, within ₹1.
- A bank line is unreconciled for a month if its voucher is dated after that month end.
- A second voucher is a duplicate only if a matching one within 10 days has the bank line and this one has none.
- The same bill posted twice in SAP (`HEH/752/26-27` and `HEH-752`) is flagged on the later posting. Both were really paid, so both stay linked and both count in the figures.
- When a combined receipt is short by bank charges, every voucher in it gets `amount_mismatch`.
- A voucher on the wrong side of the books is linked to its bank line and flagged `needs_review`.
- Vouchers near the end of the data whose bank line has not arrived are `unmatched`. They clear when the next month is loaded.
- Amounts are stored as whole paise, so totals have no rounding drift.

## Not done

The bonus rule engine. I spent the time on the core instead.
