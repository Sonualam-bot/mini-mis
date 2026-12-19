"""Find payments typed twice in Tally and bills posted twice in SAP."""
from . import settings


def flag_duplicate_vouchers(vouchers, results):
    """A voucher with no bank line, whose twin has one, was typed twice. Returns the copies' ids."""
    duplicates = set()
    for copy in (v for v in vouchers if not v.bank_lines):
        for original in (v for v in vouchers if v.bank_lines):
            if is_same_payment(copy, original):
                word = "payment" if copy.amount < 0 else "receipt"
                results.flag("tally", copy.id, "duplicate", f"Same {word} entered twice (see {original.id})")
                duplicates.add(copy.id)
                break
    return duplicates


def is_same_payment(first, second):
    return (first.ledger == second.ledger and first.amount == second.amount
            and first.bill_numbers == second.bill_numbers
            and abs((first.date - second.date).days) <= settings.DUPLICATE_WITHIN_DAYS)


def flag_duplicate_invoices(invoices, results):
    """Same party, bill number and net amount, even if the reference is spelled differently."""
    first_posting = {}
    for invoice in invoices:          # already in posting date order
        bill = (invoice.party_id, invoice.number, invoice.net)
        original = first_posting.setdefault(bill, invoice)
        if original is not invoice:
            results.flag("sap", invoice.id, "duplicate",
                         f"Same bill {invoice.reference} posted twice (see {original.id}): check before paying")
