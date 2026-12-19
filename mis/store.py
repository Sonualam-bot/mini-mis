"""All database reading and writing for the matching step and the MIS."""
import json
import sqlite3
from datetime import date
from pathlib import Path

from .models import BankLine, Invoice, Voucher


def connect(path):
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript((Path(__file__).parent / "schema.sql").read_text())
    return connection


def load_invoices(connection):
    return [Invoice(row["doc_no"], row["doc_type"] == "Sales", row["party_id"], row["reference"],
                    date.fromisoformat(row["posting_date"]), row["net"], row["gross"])
            for row in connection.execute("SELECT * FROM invoice ORDER BY posting_date, doc_no")]


def load_vouchers(connection):
    return [Voucher(row["voucher_no"], row["vtype"].lower() == "journal", date.fromisoformat(row["vdate"]),
                    row["ledger"], row["narration"], row["amount"], row["party_id"], row["kind"])
            for row in connection.execute("SELECT * FROM voucher ORDER BY vdate, voucher_no")]


def load_bank_lines(connection):
    return [BankLine(row["txn_id"], date.fromisoformat(row["txn_date"]), row["description"], row["bank_ref"] or "",
                     row["amount"], row["balance"], row["party_id"], row["kind"])
            for row in connection.execute("SELECT * FROM bank_line ORDER BY seq")]


def save_results(connection, vouchers, results, tds_rates):
    """Replace the previous run's links and exceptions. All links of one voucher share a match_id."""
    links_of = {}
    for link in results.links:
        links_of.setdefault(link.voucher_id, []).append(link)
    linked_vouchers = [v.id for v in vouchers if v.id in links_of]
    with connection:
        connection.execute("DELETE FROM link")
        connection.execute("DELETE FROM exception")
        for number, voucher_id in enumerate(linked_vouchers, start=1):
            connection.executemany(
                "INSERT INTO link VALUES (?,?,?,?,?,?,?,?,?)",
                [(link.left_source, link.left_id, link.right_source, link.right_id, f"M{number:05d}",
                  link.match_type, link.confidence, link.rule, link.reason) for link in links_of[voucher_id]])
        connection.executemany(
            "INSERT INTO exception VALUES (?,?,?,?)",
            [(source, record_id, kind, note) for (source, record_id), (kind, note) in results.exceptions.items()])
        connection.executemany("UPDATE party SET tds_percent=? WHERE party_id=?",
                               [(rate * 100, party_id) for party_id, rate in tds_rates.items()])


def save_mis(connection, figures):
    with connection:
        connection.execute("DELETE FROM mis_month")
        connection.executemany("INSERT INTO mis_month VALUES (?,?)",
                               [(month, json.dumps(values)) for month, values in figures.items()])
