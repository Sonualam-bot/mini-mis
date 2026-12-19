"""Dashboard. It only displays what the run wrote, so it cannot disagree with the output files.

    .venv/bin/streamlit run dashboard.py -- --output <folder>
"""
import argparse
import csv
import json
import sqlite3
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

parser = argparse.ArgumentParser()
parser.add_argument("--output", default="output")
folder = Path(parser.parse_known_args()[0].output)


def inr(value, decimals=2):
    """1234567.5 -> ₹12,34,567.50 (Indian digit grouping)."""
    whole, _, frac = f"{abs(value):.{decimals}f}".partition(".")
    head, tail = whole[:-3], whole[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return ("-" if value < 0 else "") + "₹" + ",".join(groups + [tail]) + (f".{frac}" if frac else "")


st.set_page_config(page_title="Mini MIS", layout="wide")
st.title("Monthly MIS")
if not (folder / "mis_summary.json").exists() or not (folder / "mis.db").exists():      # mis.db is not in Git
    st.error(f"No results in '{folder}'. Run ./run --input <data> --output {folder} first.")
    st.stop()

figures = json.loads((folder / "mis_summary.json").read_text())
months = sorted(figures)
label = lambda m: pd.Period(m).strftime("%B %Y")
month = st.selectbox("Month", months, index=len(months) - 1, format_func=label)
selected = figures[month]

rows = [[("Revenue", "revenue"), ("Expenses", "expenses"), ("Net cash flow", "net_cash_flow"),
         ("Closing bank balance", "closing_bank_balance")],
        [("Receivables outstanding", "receivables_outstanding"), ("Payables outstanding", "payables_outstanding"),
         ("Unreconciled bank lines", "unreconciled_count"), ("Unreconciled amount", "unreconciled_amount")]]
for row in rows:
    for col, (name, key) in zip(st.columns(4), row):
        col.metric(name, str(selected[key]) if key.endswith("count") else inr(selected[key]), border=True)

left, right = st.columns(2)
with left:
    st.subheader("Revenue and expenses by month")
    trend = pd.DataFrame([{"Month": pd.Period(m).strftime("%b %Y"), "Figure": n, "Lakh": figures[m][k] / 1e5,
                           "Amount": inr(figures[m][k])}
                          for m in months for n, k in (("Revenue", "revenue"), ("Expenses", "expenses"))])
    st.altair_chart(
        alt.Chart(trend).mark_bar(cornerRadiusEnd=4, size=26).encode(
            x=alt.X("Month:N", sort=None, title=None, axis=alt.Axis(labelAngle=0)),
            xOffset=alt.XOffset("Figure:N", sort=["Revenue", "Expenses"]),
            y=alt.Y("Lakh:Q", title="₹ lakh"),
            color=alt.Color("Figure:N", sort=["Revenue", "Expenses"], title=None, legend=alt.Legend(orient="top"),
                            scale=alt.Scale(domain=["Revenue", "Expenses"], range=["#257de0", "#f47230"])),
            tooltip=["Month", "Figure", "Amount"]).properties(height=300), width="stretch")
with right:
    st.subheader(f"Top 5 vendors, {label(month)}")
    st.dataframe(pd.DataFrame([{"Vendor": v["vendor"], "Net purchases": inr(v["net_amount"])}
                               for v in selected["top_5_vendors"]]), hide_index=True, width="stretch")

st.subheader("All months")
st.dataframe(pd.DataFrame({label(m): {n: str(figures[m][k]) if k.endswith("count") else inr(figures[m][k])
                                      for row in rows for n, k in row} for m in months}), width="stretch")

# Records carry no date in exceptions.csv, so the date and amount come from the run's database.
connection = sqlite3.connect(f"file:{folder / 'mis.db'}?mode=ro", uri=True)
details = {(r[0], r[1]): r[2:] for r in connection.execute(
    """SELECT 'sap', doc_no, posting_date, gross FROM invoice
       UNION ALL SELECT 'tally', voucher_no, vdate, abs(amount) FROM voucher
       UNION ALL SELECT 'bank', txn_id, txn_date, abs(amount) FROM bank_line""")}
connection.close()
with open(folder / "exceptions.csv", encoding="utf-8") as fh:
    exceptions = [{"Source": r["source"], "Record": r["record_id"], "Date": details[r["source"], r["record_id"]][0],
                   "Amount": inr(details[r["source"], r["record_id"]][1] / 100), "Type": r["exception_type"], "Note": r["note"]}
                  for r in csv.DictReader(fh)]
shown = [e for e in exceptions if e["Date"].startswith(month)]
st.subheader(f"Exceptions, {label(month)} ({len(shown)})")
st.dataframe(pd.DataFrame(shown), hide_index=True, width="stretch")
