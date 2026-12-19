"""Run with:  MIS_DATA=<data folder> python3 -m unittest discover tests"""
import csv
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from mis import cli, parse  # noqa: E402
from mis.models import BankLine, Invoice, Voucher  # noqa: E402
from mis.reconcile import reconcile  # noqa: E402

DATA = Path(os.environ.get("MIS_DATA", ROOT / "data"))
FILES = ("matches.csv", "exceptions.csv", "mis_summary.json")


def rows(path):
    with open(path, encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


class Parsing(unittest.TestCase):
    def test_amounts(self):
        self.assertEqual(parse.parse_paise("16,11,944.26"), 161194426)
        self.assertEqual(parse.parse_paise(""), 0)

    def test_dates(self):
        for text in ("4-Jul-26", "04/07/2026", "04.07.2026", "2026-07-04"):
            self.assertEqual(parse.parse_date(text), date(2026, 7, 4))

    def test_bill_numbers(self):
        self.assertEqual(parse.bill_numbers("bill no SBC/897/26-27 vide chq no 000341"), ["897"])
        self.assertEqual(parse.bill_numbers("against Inv 2129, 2144"), ["2129", "2144"])


def invoice(number, net):
    return Invoice(f"S{number}", True, "C1", f"INV-{number}", date(2026, 7, 1), net * 100, net * 100)


def receipt(voucher_id, rupees, narration="Recd"):
    return Voucher(voucher_id, False, date(2026, 7, 10), "Customer", narration, rupees * 100, "C1", "party")


def credit(line_id, rupees):
    return BankLine(line_id, date(2026, 7, 10), "NEFT CR-ABCD0123456-CUSTOMER", "", rupees * 100, 0, "C1", "party")


class Rules(unittest.TestCase):
    """The rules on tiny made-up records. No database or files needed."""

    def pairs(self, results, match_types=("exact", "fuzzy")):
        return {(link.left_id, link.right_id) for link in results.links if link.match_type in match_types}

    def test_mistyped_bill_number_is_found_by_amount(self):
        results, _ = reconcile([invoice(2113, 5000), invoice(2150, 7000)],
                               [receipt("R1", 5000, "against Inv 2131")], [credit("B1", 5000)])
        self.assertEqual(self.pairs(results), {("S2113", "R1"), ("R1", "B1")})

    def test_equal_candidates_go_to_review(self):
        results, _ = reconcile([invoice(2113, 5000), invoice(2150, 5000)], [receipt("R1", 5000)], [credit("B1", 5000)])
        self.assertEqual(self.pairs(results, ("review",)), {("S2113", "R1"), ("S2150", "R1")})
        self.assertEqual(results.exceptions["tally", "R1"][0], "needs_review")

    def test_payment_typed_twice(self):
        results, _ = reconcile([invoice(2113, 5000)], [receipt("R1", 5000), receipt("R2", 5000)], [credit("B1", 5000)])
        self.assertEqual(results.exceptions, {("tally", "R2"): ("duplicate", "Same receipt entered twice (see R1)")})

    def test_new_customer_gets_the_usual_tds_rate(self):
        known = Invoice("S1", True, "C2", "INV-1001", date(2026, 7, 1), 100000, 118000)      # paid less 2%
        paid = Voucher("R1", False, date(2026, 7, 10), "Other", "Recd", 116000, "C2", "party")
        new = [Invoice(f"S{n}", True, "C1", f"INV-{n}", date(2026, 7, 1), 100000 * n, 118000 * n) for n in (2, 3)]
        both = receipt("R2", 5800)                                                           # two bills, less 2%
        results, rates = reconcile([known] + new, [paid, both], [])
        self.assertEqual(rates["C1"], 0.02)
        self.assertLessEqual({("S2", "R2"), ("S3", "R2")}, self.pairs(results))

    def test_combined_credit_less_bank_charge(self):
        results, _ = reconcile([invoice(2113, 5000), invoice(2150, 7000)],
                               [receipt("R1", 5000), receipt("R2", 7000)], [credit("B1", 11970)])
        self.assertLessEqual({("R1", "B1"), ("R2", "B1")}, self.pairs(results))
        self.assertEqual({kind for kind, _ in results.exceptions.values()}, {"amount_mismatch"})


class WholeRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        args = ["--input", str(DATA), "--output", str(cls.tmp)]
        cli.main(args)
        cls.first = {f: (cls.tmp / f).read_bytes() for f in FILES}
        cli.main(args)          # same database again

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_second_run_changes_nothing(self):
        for f in FILES:
            self.assertEqual(self.first[f], (self.tmp / f).read_bytes(), f)

    def test_july_mis_matches_key(self):
        mine = json.loads(self.first["mis_summary.json"])["2026-07"]
        self.assertEqual(mine, json.loads((DATA / "answer_key_july/mis_summary.json").read_text())["2026-07"])

    def test_july_links_match_key(self):
        pair = lambda r: (r["left_id"], r["right_id"])
        mine = {pair(r) for r in rows(self.tmp / "matches.csv")}
        july = {r["Voucher No"] for r in rows(DATA / "tally_vouchers.csv") if parse.parse_date(r["Date"]).month == 7}
        key = {pair(r) for r in rows(DATA / "answer_key_july/matches.csv")}
        self.assertEqual({p for p in mine if p[0] in july or p[1] in july}, key)

    def test_every_money_record_is_explained(self):
        seen = {(r["source"], r["record_id"]) for r in rows(self.tmp / "exceptions.csv")}
        for r in rows(self.tmp / "matches.csv"):
            seen |= {(r["left_source"], r["left_id"]), (r["right_source"], r["right_id"])}
        for r in rows(DATA / "tally_vouchers.csv"):
            self.assertIn(("tally", r["Voucher No"]), seen)
        for r in rows(DATA / "bank_statement.csv"):
            self.assertIn(("bank", r["Txn ID"]), seen)


if __name__ == "__main__":
    unittest.main()
