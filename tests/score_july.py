"""Score an output folder against the July key, the way the brief describes."""
import csv, json, sys
from datetime import datetime
from pathlib import Path

out, data = Path(sys.argv[1]), Path(sys.argv[2])
key = data / "answer_key_july"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mis.parse import parse_date
rows = lambda p: list(csv.DictReader(open(p, encoding="utf-8-sig")))
dates = {("tally", r["Voucher No"]): parse_date(r["Date"]) for r in rows(data / "tally_vouchers.csv")}
dates |= {("bank", r["Txn ID"]): parse_date(r["Txn Date"]) for r in rows(data / "bank_statement.csv")}
dates |= {("sap", r["Document No"]): parse_date(r["Posting Date"]) for r in rows(data / "sap_invoices.csv")}
july = lambda *k: k in dates and (dates[k].year, dates[k].month) == (2026, 7)

def f1(name, mine, theirs):
    hit = len(mine & theirs)
    print(f"{name}: F1 {2*hit/(len(mine)+len(theirs)):.4f}  ({hit} right, {len(mine-theirs)} wrong, {len(theirs-mine)} missed)")
    for label, diff in (("wrong", mine - theirs), ("missed", theirs - mine)):
        for d in sorted(diff)[:15]:
            print("   ", label, d)

pair = lambda r: tuple(sorted([(r["left_source"], r["left_id"]), (r["right_source"], r["right_id"])]))
def in_july(r):
    ends = [(r["left_source"], r["left_id"]), (r["right_source"], r["right_id"])]
    if "sap" in (r["left_source"], r["right_source"]):
        ends = [e for e in ends if e[0] == "tally"]
    return any(july(*e) for e in ends)
f1("links", {pair(r) for r in rows(out / "matches.csv") if r["match_type"] != "review" and in_july(r)},
   {pair(r) for r in rows(key / "matches.csv")})
f1("exceptions", {(r["source"], r["record_id"], r["exception_type"]) for r in rows(out / "exceptions.csv") if july(r["source"], r["record_id"])},
   {(r["source"], r["record_id"], r["exception_type"]) for r in rows(key / "exceptions.csv")})
mine, theirs = (json.load(open(p / "mis_summary.json"))["2026-07"] for p in (out, key))
for k, v in theirs.items():
    ok = [x["vendor"] for x in mine[k]] == [x["vendor"] for x in v] if k == "top_5_vendors" else abs(mine[k] - v) <= 1
    print("ok  " if ok else "DIFF", k, "" if ok else (mine[k], v))
