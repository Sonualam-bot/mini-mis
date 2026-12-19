"""The three kinds of record, and the results of matching them. No database code here."""
from dataclasses import dataclass, field
from datetime import date

from . import parse


@dataclass
class Invoice:
    id: str
    is_sale: bool
    party_id: str
    reference: str
    posting_date: date
    net: int
    gross: int
    cash_due: int = 0                 # gross minus TDS, filled in by tds.py
    cash_received: int = 0

    @property
    def number(self):
        return parse.bill_number(self.reference)

    @property
    def amount_open(self):
        return self.cash_due - self.cash_received


@dataclass
class Voucher:
    id: str
    is_journal: bool
    date: date
    ledger: str
    narration: str
    amount: int                       # positive = money in, negative = money out
    party_id: str
    kind: str                         # "party", or salary / rent / charges ...
    bank_lines: list = field(default_factory=list)
    payments: dict = field(default_factory=dict)      # invoice id -> cash applied to it

    @property
    def cheque_number(self):
        return parse.cheque_number(self.narration)

    @property
    def bill_numbers(self):
        return parse.bill_numbers(self.narration)


@dataclass
class BankLine:
    id: str
    date: date
    description: str
    reference: str
    amount: int                       # positive = money in, negative = money out
    balance: int
    party_id: str
    kind: str
    vouchers: list = field(default_factory=list)

    @property
    def is_cheque(self):
        return self.description.upper().startswith(("CHQ PAID", "CLG CR"))

    @property
    def cheque_number(self):
        return self.reference.lstrip("0") if self.is_cheque else ""

    @property
    def bill_numbers(self):
        return parse.bill_numbers(parse.bank_party_text(self.description))


@dataclass
class Link:
    left_source: str
    left_id: str
    right_source: str
    right_id: str
    match_type: str                   # exact / fuzzy / review
    confidence: float
    rule: str
    reason: str

    @property
    def voucher_id(self):
        return self.left_id if self.left_source == "tally" else self.right_id


class Results:
    """Collects links and exceptions while the rules run."""

    def __init__(self):
        self.links = []
        self.exceptions = {}          # (source, record id) -> (type, note)

    def link_bank(self, voucher, bank_line, match_type, confidence, rule, reason):
        self.links.append(Link("tally", voucher.id, "bank", bank_line.id, match_type, confidence, rule, reason))
        voucher.bank_lines.append(bank_line)
        bank_line.vouchers.append(voucher)

    def link_invoice(self, invoice, voucher, cash, match_type, confidence, rule, reason):
        self.links.append(Link("sap", invoice.id, "tally", voucher.id, match_type, confidence, rule, reason))
        invoice.cash_received += cash
        voucher.payments[invoice.id] = cash

    def suggest_invoice(self, invoice, voucher, reason):
        """A possible link for a person to check. It does not count as paid."""
        self.links.append(Link("sap", invoice.id, "tally", voucher.id, "review", 0.5, "unclear", reason))

    def flag(self, source, record_id, exception_type, note):
        """At most one exception per record. The first one raised is the most specific."""
        self.exceptions.setdefault((source, record_id), (exception_type, note))
