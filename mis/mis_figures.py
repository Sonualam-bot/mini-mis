"""The monthly MIS figures, one small function per definition in the brief."""
from collections import Counter

from . import settings
from .parse import rupees


def compute_mis(invoices, vouchers, bank_lines, party_names):
    """Returns {"2026-07": {figure: value}} for every month on the bank statement."""
    months = sorted({month_of(line.date) for line in bank_lines})
    return {month: figures_for(month, invoices, vouchers, bank_lines, party_names) for month in months}


def figures_for(month, invoices, vouchers, bank_lines, party_names):
    sales = [i for i in invoices if i.is_sale]
    purchases = [i for i in invoices if not i.is_sale]
    month_lines = [b for b in bank_lines if month_of(b.date) == month]
    unreconciled = [b for b in month_lines if not linked_by_month_end(b, month)]
    paid = cash_paid_by(month, vouchers)
    return {
        "revenue": net_posted_in(month, sales),
        "expenses": net_posted_in(month, purchases),
        "net_cash_flow": rupees(sum(b.amount for b in month_lines)),
        "closing_bank_balance": rupees(month_lines[-1].balance),
        "receivables_outstanding": gross_outstanding(month, sales, paid),
        "payables_outstanding": gross_outstanding(month, purchases, paid),
        "top_5_vendors": top_vendors(month, purchases, party_names),
        "unreconciled_count": len(unreconciled),
        "unreconciled_amount": rupees(sum(abs(b.amount) for b in unreconciled)),
    }


def month_of(day):
    return day.strftime("%Y-%m")


def net_posted_in(month, invoices):
    return rupees(sum(i.net for i in invoices if month_of(i.posting_date) == month))


def linked_by_month_end(line, month):
    return any(month_of(voucher.date) <= month for voucher in line.vouchers)


def cash_paid_by(month, vouchers):
    """Cash applied to each invoice by vouchers dated on or before month end."""
    paid = Counter()
    for voucher in vouchers:
        if month_of(voucher.date) <= month:
            paid.update(voucher.payments)
    return paid


def gross_outstanding(month, invoices, paid):
    """An invoice counts at its full gross amount until its cash due is covered."""
    return rupees(sum(i.gross for i in invoices if month_of(i.posting_date) <= month
                      and paid[i.id] < i.cash_due - settings.ROUNDING_PER_INVOICE))


def top_vendors(month, purchases, party_names):
    totals = Counter()
    for invoice in purchases:
        if month_of(invoice.posting_date) == month:
            totals[invoice.party_id] += invoice.net
    return [{"vendor": party_names[party_id], "net_amount": rupees(net)} for party_id, net in totals.most_common(5)]
