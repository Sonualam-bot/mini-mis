"""Work out each party's TDS rate from its own payments, then the cash due on each invoice."""
from collections import Counter

from . import settings


def cash_after_tds(invoice, rate):
    tds_in_rupees = int(invoice.net * rate / 100 + 0.5)
    return invoice.gross - tds_in_rupees * 100


def set_cash_due(invoices, vouchers):
    """Fill in invoice.cash_due. Returns {party id: rate}."""
    customers = {i.party_id for i in invoices if i.is_sale}
    vendors = {i.party_id for i in invoices if not i.is_sale}
    rates = {**learn_rates(customers, invoices, vouchers), **learn_rates(vendors, invoices, vouchers)}
    for invoice in invoices:
        invoice.cash_due = cash_after_tds(invoice, rates[invoice.party_id])
    return rates


def learn_rates(party_ids, invoices, vouchers):
    """A party with no evidence of its own gets the usual rate of the others in the group."""
    rates = {}
    for party_id in sorted(party_ids):
        rates[party_id] = most_common_rate([i for i in invoices if i.party_id == party_id],
                                           [v for v in vouchers if v.party_id == party_id])
    known = Counter(rate for rate in rates.values() if rate is not None)
    usual_rate = known.most_common(1)[0][0] if known else 0
    return {party_id: usual_rate if rate is None else rate for party_id, rate in rates.items()}


def most_common_rate(invoices, vouchers):
    """The rate that explains the most payments, or None. A payment that names its bill is better evidence."""
    named, any_bill = Counter(), Counter()
    for voucher in vouchers:
        for invoice in invoices:
            for rate in settings.TDS_RATES:
                if abs(cash_after_tds(invoice, rate) - abs(voucher.amount)) <= settings.ROUNDING_PER_INVOICE:
                    any_bill[rate] += 1
                    if invoice.number in voucher.bill_numbers:
                        named[rate] += 1
    evidence = named or any_bill
    return evidence.most_common(1)[0][0] if evidence else None
