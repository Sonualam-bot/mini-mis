"""Link SAP invoices to Tally vouchers.

Runs after the bank step, because the bank text often has the right bill number when Tally
has it wrong or missing. First the bill number is trusted, if the amount agrees. Then the
amount alone, within one party.
"""
from itertools import combinations

from . import parse, settings


def match_invoices_to_vouchers(invoices, vouchers, results):
    invoices_of = {}
    for invoice in invoices:
        invoices_of.setdefault(invoice.party_id, []).append(invoice)
    vouchers = [v for v in vouchers if v.party_id in invoices_of]

    match_named_bills(invoices_of, vouchers, results)
    match_named_part_payments(invoices_of, vouchers, results)
    # Each link can make another one clear, so repeat until nothing changes.
    while (match_by_amount(invoices_of, vouchers, results, bill_count=1)
           or match_two_part_payments(invoices_of, vouchers, results)):
        pass
    for bill_count in range(2, settings.MAX_INVOICES_PER_VOUCHER + 1):
        while match_by_amount(invoices_of, vouchers, results, bill_count):
            pass
    suggest_unclear_matches(invoices_of, vouchers, results)


# ---- the rules ------------------------------------------------------------------------

def match_named_bills(invoices_of, vouchers, results):
    """The bills named on the voucher or bank line add up to the amount paid."""
    for voucher in unmatched(vouchers):
        bills = named_bills(voucher, invoices_of[voucher.party_id])
        if bills and adds_up(bills, voucher):
            for bill in bills:
                link_named(bill, voucher, bill.amount_open, results)


def match_named_part_payments(invoices_of, vouchers, results):
    """One bill is named, the text says "part", and less than the full amount was paid."""
    for voucher in unmatched(vouchers):
        bills = named_bills(voucher, invoices_of[voucher.party_id])
        if len(bills) == 1 and is_part_payment(voucher) and abs(voucher.amount) < bills[0].amount_open:
            link_named(bills[0], voucher, abs(voucher.amount), results)


def match_by_amount(invoices_of, vouchers, results, bill_count):
    """No usable bill number: find the party's open bills that add up. Returns True if any linked."""
    linked_any = False
    for voucher in unmatched(vouchers):
        options = bills_that_add_up(voucher, invoices_of[voucher.party_id], bill_count)
        best = clear_winner(options, voucher)
        if best:
            for bill in best:
                link_by_amount(bill, voucher, bill.amount_open, results)
            linked_any = True
    return linked_any


def match_two_part_payments(invoices_of, vouchers, results):
    """Two part payments that together settle one bill. Returns True if a pair was linked."""
    parts = [v for v in unmatched(vouchers) if is_part_payment(v)]
    for first, second in combinations(parts, 2):
        if first.party_id != second.party_id:
            continue
        paid = abs(first.amount) + abs(second.amount)
        bills = [i for i in open_bills(first, invoices_of[first.party_id])
                 if abs(i.amount_open - paid) <= settings.ROUNDING_PER_INVOICE]
        if len(bills) == 1:
            link_by_amount(bills[0], first, abs(first.amount), results)
            link_by_amount(bills[0], second, abs(second.amount), results)
            return True
    return False


def suggest_unclear_matches(invoices_of, vouchers, results):
    """Several bills fit equally well: show them to a person instead of guessing."""
    for voucher in unmatched(vouchers):
        options = bills_that_add_up(voucher, invoices_of[voucher.party_id], 1)
        for (bill,) in options:
            results.suggest_invoice(bill, voucher, "Party and amount fit more than one invoice")
        if options:
            names = ", ".join(bill.reference for (bill,) in options)
            results.flag("tally", voucher.id, "needs_review", f"Amount fits more than one open invoice: {names}")


# ---- helpers --------------------------------------------------------------------------

def unmatched(vouchers):
    return [v for v in vouchers if not v.payments]


def open_bills(voucher, invoices):
    return [i for i in invoices if i.amount_open > 0 and i.posting_date <= voucher.date]


def is_part_payment(voucher):
    texts = [voucher.narration] + [line.description for line in voucher.bank_lines]
    return any(" part" in text.lower().replace("(", " ") for text in texts)


def own_bank_line(voucher):
    """The voucher's bank line, if no other voucher shares it."""
    if len(voucher.bank_lines) == 1 and len(voucher.bank_lines[0].vouchers) == 1:
        return voucher.bank_lines[0]
    return None


def written_numbers(voucher):
    """Every bill number written on the voucher or on its own bank line."""
    line = own_bank_line(voucher)
    return voucher.bill_numbers + (line.bill_numbers if line else [])


def named_bills(voucher, invoices):
    bills = []
    for number in dict.fromkeys(written_numbers(voucher)):
        same_number = [i for i in invoices if i.number == number]
        # A bill posted twice in SAP: prefer the exact spelling used on the voucher.
        exact = [i for i in same_number if i.reference in voucher.narration]
        bills += (exact or same_number)[:1]
    return bills


def adds_up(bills, voucher):
    """Do the open amounts equal the payment? If Tally and the bank differ, either will do."""
    line = own_bank_line(voucher)
    amounts = [abs(voucher.amount)] + ([abs(line.amount)] if line else [])
    amount_open = sum(bill.amount_open for bill in bills)
    allowed = settings.ROUNDING_PER_INVOICE * len(bills)
    return all(bill.amount_open > 0 for bill in bills) and any(abs(amount_open - a) <= allowed for a in amounts)


def bills_that_add_up(voucher, invoices, bill_count):
    return [group for group in combinations(open_bills(voucher, invoices), bill_count) if adds_up(group, voucher)]


def clear_winner(options, voucher):
    """The only option, or the one whose bill numbers look most like what was written."""
    if len(options) <= 1:
        return options[0] if options else None
    ranked = sorted(options, key=lambda group: number_likeness(group, voucher), reverse=True)
    if number_likeness(ranked[0], voucher) > number_likeness(ranked[1], voucher):
        return ranked[0]
    return None


def number_likeness(bills, voucher):
    """2 points for a bill number that was written correctly, 1 for a typing slip of it."""
    written = written_numbers(voucher)
    points = 0
    for bill in bills:
        if bill.number in written:
            points += 2
        elif any(parse.is_typing_slip(number, bill.number) for number in written):
            points += 1
    return points


def link_named(bill, voucher, cash, results):
    part = part_note(bill, voucher)
    if bill.number in voucher.bill_numbers:
        results.link_invoice(bill, voucher, cash, "exact", 1.0, "bill_number",
                             f"Reference {bill.reference} in narration{part}")
    else:
        results.link_invoice(bill, voucher, cash, "exact", 0.95, "bill_number",
                             f"Reference {bill.reference} in bank description{part}")


def link_by_amount(bill, voucher, cash, results):
    results.link_invoice(bill, voucher, cash, "fuzzy", 0.85, "party_and_amount",
                         f"Party, amount (net of TDS) and date{part_note(bill, voucher)}")


def part_note(bill, voucher):
    return "; part payment" if is_part_payment(voucher) or bill.cash_received else ""
