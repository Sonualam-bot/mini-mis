"""Link Tally vouchers to bank lines. Surest rule first; each rule sees only what is left."""
from itertools import combinations

from . import parse, settings


def match_vouchers_to_bank(vouchers, bank_lines, results):
    payments = [v for v in vouchers if not v.is_journal]
    journals = [v for v in vouchers if v.is_journal]
    match_same_cheque(payments, bank_lines, results)
    match_same_amount(payments, bank_lines, results)
    match_combined_bank_line(payments, bank_lines, results)
    match_slightly_different_amount(payments, bank_lines, results)
    match_wrong_direction(payments, bank_lines, results)
    match_month_end_journals(journals, bank_lines, results)


# ---- the rules ------------------------------------------------------------------------

def match_same_cheque(vouchers, bank_lines, results):
    for voucher, line in possible_pairs(vouchers, bank_lines):
        if voucher.cheque_number and voucher.cheque_number == line.cheque_number and voucher.amount == line.amount:
            results.link_bank(voucher, line, "exact", 1.0, "same_cheque", "Same cheque number, amount and party")


def match_same_amount(vouchers, bank_lines, results):
    for voucher, line in possible_pairs(vouchers, bank_lines):
        if voucher.amount == line.amount:
            results.link_bank(voucher, line, "exact", 1.0, "same_amount", "Same amount, party and date window")


def match_combined_bank_line(vouchers, bank_lines, results):
    """One bank line pays several vouchers, perhaps less a small charge on a receipt."""
    for line in unmatched_lines(bank_lines):
        candidates = [v for v in unmatched_vouchers(vouchers) if v.party_id and could_match(v, line)]
        groups = [group for size in range(2, settings.MAX_VOUCHERS_PER_BANK_LINE + 1)
                  for group in combinations(candidates, size)]
        exact = [g for g in groups if total(g) == line.amount]
        less_charge = [g for g in groups if line.amount > 0
                       and 0 < total(g) - line.amount <= settings.MAX_COMBINED_CHARGE]
        if len(exact) == 1:
            for voucher in exact[0]:
                results.link_bank(voucher, line, "fuzzy", 0.8, "combined", "One bank line for several vouchers")
        elif not exact and len(less_charge) == 1:
            group = less_charge[0]
            charge = parse.money(total(group) - line.amount)
            for voucher in group:
                results.link_bank(voucher, line, "fuzzy", 0.75, "combined",
                                  "One bank line for several vouchers, less bank charges")
                results.flag("tally", voucher.id, "amount_mismatch",
                             f"Combined bank credit {line.id} is Rs {charge} less than its {len(group)} vouchers: "
                             "customer's bank deducted charges")


def match_slightly_different_amount(vouchers, bank_lines, results):
    for voucher, line in possible_pairs(vouchers, bank_lines):
        if voucher.party_id and amounts_nearly_agree(voucher.amount, line.amount):
            results.link_bank(voucher, line, "fuzzy", 0.8, "amount_differs",
                              "Same transaction, amounts differ (see exceptions)")
            results.flag("tally", voucher.id, "amount_mismatch", describe_difference(voucher, line))


def match_wrong_direction(vouchers, bank_lines, results):
    """A payment entered in Tally as a receipt, or the reverse."""
    for voucher, line in possible_pairs(vouchers, bank_lines):
        if voucher.party_id and voucher.amount == -line.amount:
            entered, actual = ("Receipt", "Payment") if voucher.amount > 0 else ("Payment", "Receipt")
            results.link_bank(voucher, line, "fuzzy", 0.7, "wrong_direction",
                              "Same party and amount, but opposite direction")
            results.flag("tally", voucher.id, "needs_review",
                         f"Entered as a {entered} but the bank shows a {actual.lower()} ({line.id}): "
                         f"change it to a {actual}")


def match_month_end_journals(journals, bank_lines, results):
    """One journal books all of a month's bank charges, or its interest."""
    for journal in journals:
        lines = [b for b in unmatched_lines(bank_lines) if b.kind == journal.kind
                 and (b.date.year, b.date.month) == (journal.date.year, journal.date.month)]
        booked = lines_booked_by(journal, lines)
        if booked is None:
            results.flag("tally", journal.id, "amount_mismatch",
                         f"Journal says {parse.money(abs(journal.amount))}, "
                         f"bank lines add up to {parse.money(abs(total(lines)))}")
            continue
        for line in booked:
            if journal.kind == "interest":
                results.link_bank(journal, line, "exact", 1.0, "journal", "Journal books this interest credit")
            else:
                results.link_bank(journal, line, "fuzzy", 0.8, "journal", "Monthly journal books this bank charge")


# ---- helpers --------------------------------------------------------------------------

def total(records):
    return sum(record.amount for record in records)


def unmatched_vouchers(vouchers):
    return [v for v in vouchers if not v.bank_lines]


def unmatched_lines(bank_lines):
    return [b for b in bank_lines if not b.vouchers]


def could_match(voucher, line):
    """Same party (or same kind, such as salary) and dates close enough."""
    if (voucher.party_id, voucher.kind) != (line.party_id, line.kind):
        return False
    days_later = (line.date - voucher.date).days
    by_cheque = voucher.cheque_number or line.is_cheque
    latest = settings.CHEQUE_DAYS_AFTER_VOUCHER if by_cheque else settings.BANK_DAYS_AFTER_VOUCHER
    return -settings.BANK_DAYS_BEFORE_VOUCHER <= days_later <= latest


def possible_pairs(vouchers, bank_lines):
    """Pairs still free, best first: same bill number, then closest amount, then closest date.

    Earlier vouchers win ties, so when a payment was typed twice the later copy is left over.
    """
    pairs = [(v, b) for v in unmatched_vouchers(vouchers) for b in unmatched_lines(bank_lines) if could_match(v, b)]
    pairs.sort(key=lambda pair: (
        not set(pair[0].bill_numbers) & set(pair[1].bill_numbers),
        abs(pair[0].amount - pair[1].amount),
        abs((pair[0].date - pair[1].date).days),
        pair[0].date, pair[0].id, pair[1].id))
    for voucher, line in pairs:
        if not voucher.bank_lines and not line.vouchers:     # may have been linked since
            yield voucher, line


def amounts_nearly_agree(voucher_amount, bank_amount):
    if (voucher_amount > 0) != (bank_amount > 0):
        return False
    if abs(voucher_amount - bank_amount) <= settings.MAX_SMALL_DIFFERENCE:
        return True
    return parse.is_typing_slip(str(abs(voucher_amount)), str(abs(bank_amount)))


def describe_difference(voucher, line):
    shortfall = voucher.amount - line.amount
    if voucher.amount > 0 and 0 < shortfall <= settings.MAX_SMALL_DIFFERENCE:
        return f"Bank credit is Rs {parse.money(shortfall)} less than the voucher: customer's bank deducted charges"
    verb = "received" if line.amount > 0 else "paid"
    return f"Voucher says {parse.money(abs(voucher.amount))}, bank {verb} {parse.money(abs(line.amount))}"


def lines_booked_by(journal, lines):
    """All the lines, or all but the fewest that explain the gap. None if nothing adds up."""
    gap = total(lines) - journal.amount
    for missing_count in range(settings.MAX_LINES_MISSING_FROM_JOURNAL + 1):
        for missing in combinations(lines, missing_count):
            if total(missing) == gap:
                return [line for line in lines if line not in missing]
    return None
