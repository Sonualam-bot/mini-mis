"""Every number the matching rules depend on, in one place."""

BANK_DAYS_BEFORE_VOUCHER = 4
BANK_DAYS_AFTER_VOUCHER = 6
CHEQUE_DAYS_AFTER_VOUCHER = 45        # a cheque can take weeks to clear
DUPLICATE_WITHIN_DAYS = 10

# Money is in paise: 100 paise = 1 rupee.
ROUNDING_PER_INVOICE = 100            # TDS is rounded to the rupee
MAX_SMALL_DIFFERENCE = 20000          # Rs 200: charges kept back, or a small typing slip
MAX_COMBINED_CHARGE = 5000            # Rs 50: charge on one credit covering several vouchers

MAX_VOUCHERS_PER_BANK_LINE = 4
MAX_INVOICES_PER_VOUCHER = 5
MAX_LINES_MISSING_FROM_JOURNAL = 3

TDS_RATES = (0, 0.001, 0.01, 0.02, 0.05, 0.10)
