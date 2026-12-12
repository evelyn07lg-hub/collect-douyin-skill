"""Parse presentation values for filtering only, never as counted likes."""
from decimal import Decimal
import re

def displayed_value(raw):
    text = str(raw or '').strip()
    if raw == 0:
        return Decimal(0)
    if re.fullmatch(r'(?:\d+|\d{1,3}(?:,\d{3})+)', text):
        return Decimal(text.replace(',', ''))
    match = re.fullmatch(r'(\d+(?:\.\d+)?)([万亿wWkK]|\+)', text)
    if not match or (match[2] == '+' and '.' in match[1]):
        return None
    return Decimal(match[1]) * {'万':10000,'亿':100000000,'w':10000,'k':1000,'+':1}[match[2].lower()]

def shown_meets(raw, minimum):
    value = displayed_value(raw)
    if value is None:
        return None
    if value >= minimum:
        return True
    # e.g. 1万+ is only a lower bound, not evidence it is under 3万.
    return None if str(raw).strip().endswith('+') else False
