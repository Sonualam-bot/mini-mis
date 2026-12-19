"""run --input <folder> --output <folder>"""
import argparse
from pathlib import Path

from . import store
from .ingest import ingest
from .mis_figures import compute_mis
from .output import write_outputs
from .reconcile import reconcile


def main(arguments=None):
    parser = argparse.ArgumentParser(prog="run", description="Reconcile SAP, Tally and bank data and write the MIS.")
    parser.add_argument("--input", required=True, type=Path, help="folder with the three CSVs")
    parser.add_argument("--output", required=True, type=Path, help="folder for the results")
    options = parser.parse_args(arguments)
    options.output.mkdir(parents=True, exist_ok=True)

    connection = store.connect(options.output / "mis.db")
    row_counts = ingest(connection, options.input)

    invoices = store.load_invoices(connection)
    vouchers = store.load_vouchers(connection)
    bank_lines = store.load_bank_lines(connection)
    results, tds_rates = reconcile(invoices, vouchers, bank_lines)
    store.save_results(connection, vouchers, results, tds_rates)

    party_names = dict(connection.execute("SELECT party_id, name FROM party").fetchall())
    figures = compute_mis(invoices, vouchers, bank_lines, party_names)
    store.save_mis(connection, figures)
    write_outputs(connection, options.output)
    connection.close()
    print(f"Loaded {row_counts}. {len(results.links)} links, {len(results.exceptions)} exceptions, "
          f"months: {', '.join(figures)}")
    print(f"Wrote matches.csv, exceptions.csv and mis_summary.json to {options.output}")


if __name__ == "__main__":
    main()
