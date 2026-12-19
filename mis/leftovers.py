"""Whatever has no link gets an exception, so no voucher or bank line goes unexplained."""

NOT_BOOKED = {"charges": "Bank charge not booked in Tally", "interest": "Interest credit not booked in Tally"}


def flag_leftovers(vouchers, bank_lines, results):
    for voucher in vouchers:
        if not voucher.bank_lines:
            note = (f"Cheque {voucher.cheque_number} not cleared at the bank yet" if voucher.cheque_number
                    else "No bank line found for this voucher")
            results.flag("tally", voucher.id, "unmatched", note)
        elif voucher.party_id and not voucher.payments:
            results.flag("tally", voucher.id, "needs_review",
                         "Money moved, but it is not clear which open invoice of this party it pays")
    for line in bank_lines:
        if not line.vouchers:
            direction = "receipt" if line.amount > 0 else "payment"
            results.flag("bank", line.id, "unmatched",
                         NOT_BOOKED.get(line.kind, f"Bank {direction} not booked in Tally"))
