"""Load the three CSVs into SQLite. Every write is an upsert, so re-running is safe."""
import csv
import json

from . import parse
from .parties import PartyFinder

FILES = {                             # source -> (file name, ID column)
    "sap": ("sap_invoices.csv", "Document No"),
    "tally": ("tally_vouchers.csv", "Voucher No"),
    "bank": ("bank_statement.csv", "Txn ID"),
}


def ingest(connection, folder):
    """Returns how many rows each file had."""
    rows = {source: read_csv(folder, source) for source in FILES}
    with connection:                  # all or nothing
        for source in FILES:
            save_raw(connection, source, rows[source])
        save_invoices(connection, rows["sap"])
        party_names = dict(connection.execute("SELECT party_id, name FROM party").fetchall())
        finder = PartyFinder(party_names)
        save_vouchers(connection, rows["tally"], finder)
        save_bank_lines(connection, rows["bank"], finder)
        save_aliases(connection, finder)
    return {source: len(source_rows) for source, source_rows in rows.items()}


def read_csv(folder, source):
    file_name, id_column = FILES[source]
    path = folder / file_name
    if not path.exists():
        raise SystemExit(f"Missing input file: {path}")
    with open(path, encoding="utf-8-sig", newline="") as file:
        rows = [{column.strip(): (value or "").strip() for column, value in row.items() if column}
                for row in csv.DictReader(file)]
    if rows and id_column not in rows[0]:
        raise SystemExit(f"{path} has no '{id_column}' column")
    return [row for row in rows if row[id_column]]


def upsert(connection, table, key, record):
    columns = list(record)
    updates = ", ".join(f"{c}=excluded.{c}" for c in columns if c != key)
    connection.execute(
        f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))}) "
        f"ON CONFLICT({key}) DO UPDATE SET {updates}", list(record.values()))


def iso_date(text):
    return parse.parse_date(text).isoformat() if text else None


def save_raw(connection, source, rows):
    id_column = FILES[source][1]
    connection.executemany(
        "INSERT INTO raw_record VALUES (?,?,?) "
        "ON CONFLICT(source, record_id) DO UPDATE SET payload=excluded.payload",
        [(source, row[id_column], json.dumps(row, ensure_ascii=False)) for row in rows])


def save_invoices(connection, rows):
    for row in rows:
        is_sale = row["Document Type"].lower() == "sales"
        upsert(connection, "party", "party_id", {
            "party_id": row["Customer/Vendor ID"],
            "name": row["Customer/Vendor Name"],
            "role": "customer" if is_sale else "vendor"})
        upsert(connection, "invoice", "doc_no", {
            "doc_no": row["Document No"],
            "doc_type": "Sales" if is_sale else "Purchase",
            "party_id": row["Customer/Vendor ID"],
            "reference": row["Reference"],
            "posting_date": iso_date(row["Posting Date"]),
            "due_date": iso_date(row["Due Date"]),
            "net": parse.parse_paise(row["Net Amount"]),
            "gst": parse.parse_paise(row["GST Amount"]),
            "gross": parse.parse_paise(row["Gross Amount"])})


def save_vouchers(connection, rows, finder):
    for row in rows:
        is_journal = row["Voucher Type"].lower() == "journal"
        party_id = None if is_journal else finder.find(row["Party Ledger"])
        upsert(connection, "voucher", "voucher_no", {
            "voucher_no": row["Voucher No"],
            "vtype": row["Voucher Type"],
            "vdate": iso_date(row["Date"]),
            "ledger": row["Party Ledger"],
            "narration": row["Narration"],
            "amount": parse.parse_paise(row["Debit"]) - parse.parse_paise(row["Credit"]),
            "party_id": party_id,
            "kind": "party" if party_id else parse.non_party_kind(f"{row['Party Ledger']} {row['Narration']}")})


def save_bank_lines(connection, rows, finder):
    for position, row in enumerate(rows):
        party_id = finder.find(parse.bank_party_text(row["Description"]))
        upsert(connection, "bank_line", "txn_id", {
            "txn_id": row["Txn ID"],
            "seq": position,
            "txn_date": iso_date(row["Txn Date"]),
            "value_date": iso_date(row["Value Date"]),
            "description": row["Description"],
            "bank_ref": row["Ref / Cheque No"],
            "amount": parse.parse_paise(row["Credit"]) - parse.parse_paise(row["Debit"]),
            "balance": parse.parse_paise(row["Balance"]),
            "party_id": party_id,
            "kind": "party" if party_id else parse.non_party_kind(row["Description"])})


def save_aliases(connection, finder):
    connection.execute("DELETE FROM party_alias")
    connection.executemany("INSERT INTO party_alias VALUES (?,?,?)",
                           [(text, party_id, score) for text, (party_id, score) in finder.found.items()])
