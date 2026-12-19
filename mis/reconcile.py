"""The order of the reconciliation steps. Each step lives in its own file."""
from .bank_matching import match_vouchers_to_bank
from .duplicates import flag_duplicate_invoices, flag_duplicate_vouchers
from .invoice_matching import match_invoices_to_vouchers
from .leftovers import flag_leftovers
from .models import Results
from .tds import set_cash_due


def reconcile(invoices, vouchers, bank_lines):
    """Returns (results, {party id: TDS rate}). Needs only the records, not the database."""
    results = Results()
    match_vouchers_to_bank(vouchers, bank_lines, results)
    flag_duplicate_invoices(invoices, results)
    duplicates = flag_duplicate_vouchers(vouchers, results)
    real_vouchers = [v for v in vouchers if v.id not in duplicates]
    tds_rates = set_cash_due(invoices, real_vouchers)
    match_invoices_to_vouchers(invoices, real_vouchers, results)
    flag_leftovers(vouchers, bank_lines, results)
    return results, tds_rates
