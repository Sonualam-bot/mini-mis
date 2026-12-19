"""Work out each party's TDS rate from its own payments, then the cash due on each invoice."""
from collections import Counter

from . import settings


def cash_after_tds(invoice, rate):
    tds_in_rupees = int(invoice.net * rate / 100 + 0.5)
    return invoice.gross - tds_in_rupees * 100


def set_cash_due(invoices, vouchers):
    """Fill in invoice.cash_due. Returns {party id: rate}."""
    rates = {}
    for party_id in sorted({i.party_id for i in invoices}):
        party_invoices = [i for i in invoices if i.party_id == party_id]
        party_vouchers = [v for v in vouchers if v.party_id == party_id]
        rates[party_id] = most_common_rate(party_invoices, party_vouchers)
        for invoice in party_invoices:
            invoice.cash_due = cash_after_tds(invoice, rates[party_id])
    return rates


def most_common_rate(invoices, vouchers):
    """The rate that explains the most payments. A payment that names its bill is better evidence."""
    named, any_bill = Counter(), Counter()
    for voucher in vouchers:
        for invoice in invoices:
            for rate in settings.TDS_RATES:
                if abs(cash_after_tds(invoice, rate) - abs(voucher.amount)) <= settings.ROUNDING_PER_INVOICE:
                    any_bill[rate] += 1
                    if invoice.number in voucher.bill_numbers:
                        named[rate] += 1
    evidence = named or any_bill
    return evidence.most_common(1)[0][0] if evidence else 0
