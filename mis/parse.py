"""Turn the raw text in the CSVs into proper types. Money is held as integer paise."""
import re
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP

DATE_FORMATS = ("%d.%m.%Y", "%d-%b-%y", "%d-%b-%Y", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y")


def parse_date(text: str) -> date:
    text = text.strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Unrecognised date: {text!r}")


def parse_paise(text) -> int:
    """'16,11,944.26' -> 161194426. Blank -> 0."""
    text = (text or "").replace(",", "").replace("₹", "").strip()
    if not text:
        return 0
    return int((Decimal(text) * 100).quantize(Decimal(1), ROUND_HALF_UP))


def rupees(paise: int) -> float:
    return round(paise / 100, 2)


def money(paise: int) -> str:
    return f"{paise / 100:.2f}"


def bill_number(reference: str) -> str:
    """The part that identifies a bill: 'INV-2113' -> '2113', 'SBC/897/26-27' -> '897'."""
    match = re.search(r"\d+", reference)
    return match.group(0) if match else ""


def bill_numbers(text: str) -> list:
    """Numbers in free text that could be bill numbers.

    Financial years (/26-27), cheque numbers and bank codes are removed first.
    """
    text = re.sub(r"(?<=\d)/\d\d-\d\d\b", " ", text)
    text = re.sub(r"(?i)\bch(?:q|eque)\.?\s*no\.?\s*\d+", " ", text)
    return re.findall(r"(?<!\d)\d{3,5}(?!\d)", text)


def cheque_number(text: str) -> str:
    match = re.search(r"(?i)\bch(?:q|eque)\.?\s*no\.?\s*(\d+)", text)
    return match.group(1).lstrip("0") if match else ""


BANK_PARTY = re.compile(
    r"^(?:(?:NEFT|RTGS|IMPS|UPI)\s+(?:DR|CR)-[A-Z0-9]+-|CHQ PAID-\d+-|CLG CR-\d+-)(.*)$", re.I)


def bank_party_text(description: str) -> str:
    """The free text after the bank codes: party name, then maybe a reference."""
    match = BANK_PARTY.match(description.strip())
    return match.group(1) if match else ""


# Money that never has an SAP invoice. First pattern that matches wins.
NON_PARTY = [
    ("charges", r"\bCHGS?\b|\bBANK CHARGES\b|\bCHARGES?\b"),
    ("interest", r"\bINTEREST\b|\bINT CR\b"),
    ("salary", r"\bSAL(?:AR(?:Y|IES))?\b|\bPAYROLL\b"),
    ("pf_esi", r"\bEPFO\b|\bPF\b|\bESIC?\b"),
    ("gst", r"\bGST\b"),
    ("tds", r"\bTDS PAYABLE\b|\bTDS DEPOSITED\b|\bCBDT\b|\bITNS"),
    ("loan", r"\bLOAN\b|\bEMI\b"),
    ("rent", r"\bRENT\b"),
]


def non_party_kind(text: str) -> str:
    for kind, pattern in NON_PARTY:
        if re.search(pattern, text.upper()):
            return kind
    return "other"


def is_typing_slip(written: str, actual: str) -> bool:
    """Same digits in another order, or exactly one digit wrong."""
    if len(written) != len(actual):
        return False
    wrong_digits = sum(a != b for a, b in zip(written, actual))
    return wrong_digits == 1 or sorted(written) == sorted(actual)
