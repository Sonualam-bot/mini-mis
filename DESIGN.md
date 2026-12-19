# Design note

## Structure

| Table | Holds |
| --- | --- |
| `raw_record` | Each source row as received |
| `party`, `party_alias` | SAP master with learned TDS rate, and how each other spelling was resolved |
| `invoice`, `voucher`, `bank_line` | Clean, typed records, keyed by the source's own ID |
| `link` | One row per pair, with type, confidence, rule and reason |
| `exception` | At most one per record, enforced by its key |
| `mis_month` | The figures for each month |

Loads are upserts on the source ID, so a repeated import cannot create duplicates. Links, exceptions and figures are rebuilt on each run, so a late voucher can correct an earlier match. Money is integer paise; money in is positive and money out is negative.

The matching code works on plain Python objects and never touches the database; `store.py` does the loading and saving. Rules can be tested on a few made-up records, and changing the database does not change the rules.

## Indexes

- `voucher(amount, vdate)` and `bank_line(amount, txn_date)`: the main lookup, same amount near a date.
- `invoice(party_id, posting_date)` and `voucher(party_id, vdate)`: a party's open invoices and payments.
- `invoice(doc_type, posting_date)` and `bank_line(txn_date, seq)`: monthly totals and closing balance.
- `link(right_source, right_id)`: trace from the bank line back; the primary key covers the other direction.

At today's size the matcher loads the tables into memory, so the matching indexes matter only once matching moves into SQL.

## For 50 clients with 10 lakh transactions a month each

That is about 5 crore rows a month.

1. **Postgres**, with `client_id` first in every key and index, partitioned by client and month, and row-level security between clients.
2. **Match in SQL.** The current code compares vouchers with bank lines in Python loops, which is too slow at that size. The `same_cheque`, `same_amount` and `bill_number` rules become indexed joins and settle most rows. Python handles only the leftovers, grouped by party.
3. **Work only on what changed.** Keep open items, match new rows against those, and lock closed months.
4. **A queue with one job per client and month**, so one large client does not hold up others and a failed job can be repeated safely.
5. **Bulk loading** with `COPY` into staging, then one upsert.
6. **Settings per client** (date windows, tolerances, TDS rates) in a table, and reviewers' decisions saved so the same question is not asked twice.
