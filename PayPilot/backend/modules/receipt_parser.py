"""
Universal Generic Receipt Parser & Arithmetic Validator.
Works across any Indian or international bill format without per-store hardcoding.
"""

from __future__ import annotations

import difflib
import re
from datetime import date, datetime
from typing import Any

from modules.ai_client import ai_client

GENERIC_HEADER_WORDS = {
    "tax invoice",
    "retail invoice",
    "bill of supply",
    "cash memo",
    "receipt",
    "invoice",
    "estimate",
    "proforma invoice",
    "duplicate",
    "original for recipient",
    "customer copy",
    "welcome",
}

SUMMARY_SYNONYMS: dict[str, list[str]] = {
    "SUBTOTAL": ["sub total", "subtotal", "item total", "total before tax", "taxable value", "taxable amt", "gross total", "net value"],
    "DISCOUNT": ["discount", "disc", "promo", "coupon", "savings", "less discount", "offer"],
    "CGST": ["cgst", "c g s t", "central gst"],
    "SGST": ["sgst", "s g s t", "state gst", "utgst"],
    "IGST": ["igst", "i g s t", "integrated gst"],
    "VAT": ["vat", "value added tax"],
    "CESS": ["cess", "gst cess"],
    "GST": ["gst", "total gst", "total tax", "taxes"],
    "SERVICE_CHARGE": ["service charge", "srv chg", "sc", "staff welfare"],
    "DELIVERY": ["delivery", "delivery charge", "shipping", "freight"],
    "PACKING": ["packing", "packaging", "packing charge", "container"],
    "ROUND_OFF": ["round off", "roundoff", "rounding", "rnd off"],
    "GRAND_TOTAL": ["grand total", "total payable", "net payable", "net amount", "bill total", "bill amount", "amount payable", "final total", "total amt", "total"],
    "PAID": ["paid", "amount paid", "cash tendered", "tendered", "received"],
    "CHANGE": ["change", "change returned", "balance returned", "return"],
    "BALANCE_DUE": ["balance due", "amount due", "due", "payable balance"],
}

_ALL_SYNONYMS: dict[str, str] = {
    syn: cls for cls, syns in SUMMARY_SYNONYMS.items() for syn in syns
}

_HEADER_WORDS = {
    "item", "items", "description", "particulars", "product", "qty", "qnty",
    "quantity", "rate", "price", "mrp", "disc", "hsn", "gst", "amount", "amt", "total",
}

_NON_MONEY_LINE_RE = re.compile(
    r"\b(gstin|fssai|cin|pan|hsn|sac|pin|pincode|ph|tel|mob|phone|bill\s*no|inv(?:oice)?\s*no|order\s*no|table\s*no|kot|date|time|batch)\b",
    re.IGNORECASE,
)

_GSTIN_RE = re.compile(r"\b(\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b", re.IGNORECASE)
_PHONE_RE = re.compile(r"(?:\+91[\-\s]?)?\b([6-9]\d{9})\b")
_PINCODE_RE = re.compile(r"\b\d{6}\b")
_MONEY_RE = re.compile(r"([-+]?\s*(?:rs\.?|inr|₹)?\s*\d{1,3}(?:,\d{2,3})*(?:\.\d{1,2})?|[-+]?\d+(?:\.\d{1,2})?)", re.IGNORECASE)


def _normalize_label(s: str) -> str:
    s = s.lower().strip()
    s = s.replace("0", "o").replace("1", "l").replace(".", " ")
    s = re.sub(r"[^a-z\s]", " ", s)
    return " ".join(s.split())


def classify_summary_label(label_text: str) -> str | None:
    """Classify a summary line label using exact synonyms + fuzzy matching."""
    cleaned = re.sub(r"@?\s*\d+(?:\.\d+)?\s*%", " ", label_text)
    norm = _normalize_label(cleaned)
    if not norm or any(w in norm.split() for w in ("qty", "quantity", "items", "pcs", "gstin", "table", "bill", "invoice", "order")):
        return None
    # Direct substring priority for tax & specific labels
    for cls in ("CGST", "SGST", "IGST", "CESS", "VAT", "SUBTOTAL", "DISCOUNT", "SERVICE_CHARGE", "DELIVERY", "PACKING", "ROUND_OFF", "CHANGE", "BALANCE_DUE", "PAID", "GRAND_TOTAL", "GST"):
        for syn in SUMMARY_SYNONYMS[cls]:
            if re.search(rf"\b{re.escape(syn)}\b", norm):
                return cls
    # Fuzzy match for OCR typos like "tota1" -> "total", "grnd totl"
    matches = difflib.get_close_matches(norm, list(_ALL_SYNONYMS.keys()), n=1, cutoff=0.72)
    if matches:
        return _ALL_SYNONYMS[matches[0]]
    return None


def _clean_num(val: float) -> int | float:
    """Return int for whole numbers (419 -> 419) and exact rounded float for decimals (31.95 -> 31.95)."""
    r = round(float(val), 2)
    return int(r) if r.is_integer() else r


def _parse_indian_number(raw: str) -> float | None:
    s = re.sub(r"(?:rs\.?|inr|₹|\s)", "", raw, flags=re.IGNORECASE).replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def _strip_non_money_tokens(line: str) -> str:
    """Remove GSTIN, phone, pincode, dates, times, HSN, percentages, and bill/table numbers."""
    out = re.sub(_GSTIN_RE, " ", line)
    out = re.sub(r"\b\d{12,16}\b", " ", out)  # FSSAI / long IDs
    out = re.sub(_PHONE_RE, " ", out)
    out = re.sub(r"@?\s*\d+(?:\.\d+)?\s*%", " ", out)  # tax % rates
    out = re.sub(r"\b\d{1,2}[-/][A-Za-z0-9]{2,3}[-/]\d{2,4}\b", " ", out)  # dates
    out = re.sub(r"\b\d{1,2}:\d{2}(?::\d{2})?\s*(?:am|pm)?\b", " ", out, flags=re.IGNORECASE)  # times
    out = re.sub(r"\b(?:table|tbl|bill|inv|invoice|order|kot|hsn|batch)\s*(?:no\.?|#|:)?\s*[A-Za-z0-9\-/]+\b", " ", out, flags=re.IGNORECASE)
    return out


def _extract_rightmost_money(line: str, allow_negative: bool = False) -> float | None:
    safe = _strip_non_money_tokens(line)
    # Fix OCR spaces around decimal point (e.g. "31 . 95" -> "31.95")
    safe = re.sub(r"(\d)\s*\.\s*(\d{1,2})\b", r"\1.\2", safe)
    nums: list[float] = []
    for m in re.finditer(r"(-?\s*\d{1,3}(?:,\d{2,3})*(?:\.\d{1,2})?|-?\d+(?:\.\d{1,2})?)", safe):
        raw = m.group(1)
        val = _parse_indian_number(raw)
        if val is None:
            continue
        if not allow_negative and val < 0:
            val = abs(val)
        if abs(val) < 10_000_000:
            nums.append(val)
    return nums[-1] if nums else None


def _extract_date_and_time(text: str) -> tuple[str, bool, bool, str | None]:
    """Extract date (Indian dd/mm first) + ambiguity flag + time string."""
    today = date.today()
    ambiguous = False
    found_date: date | None = None

    # Ordinal dates like "1st July 17" or "21st Aug 2024"
    ord_m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})\s+(\d{2,4})\b", text, re.IGNORECASE)
    if ord_m:
        day_s, mon_s, yr_s = ord_m.group(1), ord_m.group(2)[:3], ord_m.group(3)
        fmt = "%d %b %Y" if len(yr_s) == 4 else "%d %b %y"
        try:
            found_date = datetime.strptime(f"{day_s} {mon_s} {yr_s}", fmt).date()
        except ValueError:
            pass

    if found_date is None:
        patterns = [
            (r"\b(\d{4}-\d{2}-\d{2})\b", "%Y-%m-%d", False),
            (r"\b(\d{2}-[A-Za-z]{3}-\d{4})\b", "%d-%b-%Y", False),
            (r"\b(\d{2}-[A-Za-z]{3}-\d{2})\b", "%d-%b-%y", False),
            (r"\b(\d{2}[-/]\d{2}[-/]\d{4})\b", None, True),
            (r"\b(\d{2}[-/]\d{2}[-/]\d{2})\b", None, True),
        ]
        for pat, fmt, check_amb in patterns:
            m = re.search(pat, text)
            if not m:
                continue
            raw_d = m.group(1)
            if fmt:
                try:
                    found_date = datetime.strptime(raw_d, fmt).date()
                    break
                except ValueError:
                    continue
            else:
                sep = "/" if "/" in raw_d else "-"
                parts = raw_d.split(sep)
                d_i, m_i = int(parts[0]), int(parts[1])
                yr_fmt = "%Y" if len(parts[2]) == 4 else "%y"
                try:
                    found_date = datetime.strptime(raw_d, f"%d{sep}%m{sep}{yr_fmt}").date()
                    if 1 <= d_i <= 12 and 1 <= m_i <= 12 and d_i != m_i:
                        ambiguous = True
                    break
                except ValueError:
                    try:
                        found_date = datetime.strptime(raw_d, f"%m{sep}%d{sep}{yr_fmt}").date()
                        break
                    except ValueError:
                        continue

    time_str = None
    for tm in re.finditer(r"\b(\d{1,2}):(\d{2})(?::\d{2})?\s*(AM|PM)?\b", text, re.IGNORECASE):
        hh, mm = int(tm.group(1)), int(tm.group(2))
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            time_str = tm.group(0).strip()
            break
    return (found_date or today).isoformat(), found_date is not None, ambiguous, time_str


def _extract_merchant_and_meta(lines: list[str], full_text: str) -> dict[str, Any]:
    gstin_m = _GSTIN_RE.search(full_text)
    gstin = gstin_m.group(1).upper() if gstin_m else None

    phone_m = _PHONE_RE.search(full_text)
    phone = phone_m.group(1) if phone_m else None

    bill_m = re.search(r"\b(?:bill|inv(?:oice)?|order|receipt)\s*(?:no\.?|#|id)?\s*[:\-]?\s*([A-Za-z0-9\-/]{2,24})\b", full_text, re.IGNORECASE)
    bill_no = bill_m.group(1) if bill_m else None

    table_m = re.search(r"\b(?:table|tbl)\s*(?:no\.?|#)?\s*[:\-]?\s*([A-Za-z0-9\-]{1,10})\b", full_text, re.IGNORECASE)
    table_no = table_m.group(1) if table_m else None

    header_candidates: list[str] = []
    address_lines: list[str] = []
    stop_hdr = re.compile(r"\b(gstin|fssai|bill|invoice|date|time|table|qty|rate|amount|ph|tel|mob|www\.|http)\b|\d{6}", re.IGNORECASE)

    for ln in lines[:6]:
        low = ln.lower().strip(" .:-*")
        if not low or low in GENERIC_HEADER_WORDS:
            continue
        if stop_hdr.search(ln) or _PHONE_RE.search(ln):
            if len(header_candidates) >= 1:
                address_lines.append(ln)
            continue
        if len(header_candidates) < 2:
            # Join 2nd line only if short subtitle (e.g. "Veg Restaurant", "Supermarket")
            if len(header_candidates) == 0 or (len(ln) <= 28 and not any(c.isdigit() for c in ln)):
                header_candidates.append(ln.strip())
            else:
                address_lines.append(ln.strip())
        else:
            address_lines.append(ln.strip())

    merchant = " ".join(header_candidates).strip()
    if not merchant:
        upi_m = re.search(r"\b([A-Za-z0-9._-]+)@[A-Za-z0-9]+\b", full_text)
        web_m = re.search(r"(?:www\.)([A-Za-z0-9-]+)\.", full_text, re.IGNORECASE)
        if upi_m:
            merchant = re.sub(r"[._-]+", " ", upi_m.group(1)).title()
        elif web_m:
            merchant = web_m.group(1).title()
        elif gstin:
            merchant = f"Merchant ({gstin})"
        else:
            merchant = "Unknown Store"

    return {
        "merchant": merchant[:160],
        "address": ", ".join(address_lines[:3]) if address_lines else None,
        "gstin": gstin,
        "phone": phone,
        "bill_no": bill_no,
        "table_no": table_no,
    }


def _detect_column_bounds(words: list[dict[str, Any]]) -> dict[str, tuple[float, float]]:
    """Map column header names to approximate x-ranges using bounding boxes."""
    bounds: dict[str, tuple[float, float]] = {}
    for w in words:
        low = str(w["text"]).lower().strip(".:")
        if low in {"qty", "qnty", "quantity"}:
            bounds["qty"] = (w["x0"] - 25, w["x1"] + 25)
        elif low in {"rate", "price"}:
            bounds["rate"] = (w["x0"] - 30, w["x1"] + 30)
        elif low == "mrp":
            bounds["mrp"] = (w["x0"] - 30, w["x1"] + 30)
        elif low in {"disc", "discount"}:
            bounds["discount"] = (w["x0"] - 30, w["x1"] + 30)
        elif low in {"amount", "amt", "total", "value"}:
            bounds["amount"] = (w["x0"] - 40, w["x1"] + 60)
    return bounds


def _parse_item_line(line: str, pending_name: str | None = None) -> tuple[dict[str, Any] | None, str | None]:
    """Parse a single item row, supporting wrapped 2-line item names and qty/rate/amount."""
    if _NON_MONEY_LINE_RE.search(line) and not re.search(r"\b(pcs|kg|gm|ml|ltr|pack)\b", line, re.IGNORECASE):
        return None, None
    if classify_summary_label(line) is not None and not re.search(r"^\d{1,2}\s+[A-Za-z]", line):
        return None, None

    # Strip leading serial number and separate attached weight/unit suffixes (e.g. "1.5kg" -> "1.5 kg")
    work = re.sub(r"^\d{1,2}[.)]?\s+(?=[A-Za-z])", "", line).strip()
    work = re.sub(r"(\d+(?:\.\d+)?)(kg|gm|g|ml|ltr|l|pcs|pc|pkt|box|nos)\b", r"\1 \2", work, flags=re.IGNORECASE)
    # Extract trailing numbers
    tokens = work.split()
    num_tail: list[float] = []
    unit_val: str | None = None
    idx = len(tokens) - 1
    while idx >= 0:
        tok = tokens[idx].strip(",")
        low = tok.lower()
        if low in {"pcs", "pc", "kg", "g", "gm", "ml", "l", "ltr", "pkt", "box", "nos"} and num_tail:
            unit_val = low
            idx -= 1
            continue
        parsed_n = _parse_indian_number(tok) if re.fullmatch(r"(?:rs\.?|inr|₹)?[\d,]+(?:\.\d{1,2})?", tok, re.IGNORECASE) else None
        if parsed_n is not None and len(num_tail) < 5:
            num_tail.append(parsed_n)
            idx -= 1
        else:
            break

    num_tail.reverse()
    name_part = " ".join(tokens[: idx + 1]).strip(" .,-:|xX")

    if not num_tail:
        # Pure text line inside item table -> candidate wrapped item name
        if len(work) >= 2 and any(c.isalpha() for c in work):
            combined = f"{pending_name} {work}".strip() if pending_name else work
            return None, combined
        return None, pending_name

    if not name_part and pending_name:
        name_part = pending_name
    elif name_part and pending_name:
        name_part = f"{pending_name} {name_part}".strip()

    if not name_part or len(name_part) < 2:
        return None, None

    amount = num_tail[-1]
    qty = 1.0
    rate = amount
    mrp = None
    discount = 0.0

    if len(num_tail) == 2:
        # Either (qty, amount) or (rate, amount)
        if num_tail[0] <= 50 and abs(num_tail[0] * round(amount / max(num_tail[0], 1e-6), 2) - amount) < 0.5:
            qty = num_tail[0]
            rate = round(amount / qty, 2) if qty else amount
        else:
            rate = num_tail[0]
            qty = round(amount / rate, 2) if rate > 0 and amount >= rate else 1.0
    elif len(num_tail) >= 3:
        qty = num_tail[0] if num_tail[0] <= 100 else 1.0
        rate = num_tail[1]

    if amount <= 0 or amount >= 10_000_000:
        return None, None

    return {
        "name": name_part[:120],
        "qty": _clean_num(qty),
        "unit": unit_val,
        "rate": _clean_num(rate),
        "mrp": _clean_num(mrp) if mrp is not None else None,
        "discount": _clean_num(discount),
        "tax_percent": None,
        "amount": _clean_num(amount),
    }, None


def parse_universal_receipt(
    raw_text: str,
    layout_lines: list[dict[str, Any]] | None = None,
    use_ai: bool = False,
) -> dict[str, Any]:
    """Parse any receipt OCR text (and optional bounding-box lines) into the universal JSON schema."""
    lines = [ln.strip() for ln in (raw_text or "").splitlines() if ln.strip()]
    meta = _extract_merchant_and_meta(lines, raw_text or "")
    date_iso, has_date, date_ambiguous, time_str = _extract_date_and_time(raw_text or "")

    lower_all = (raw_text or "").lower()
    tax_inclusive = bool(
        re.search(r"inclusive\s+of\s+all\s+taxes|incl\.?\s+of\s+all\s+taxes|mrp\s+inclusive", lower_all)
    )
    payment_method = (
        "UPI" if ("upi" in lower_all or "@" in lower_all)
        else ("Card" if any(k in lower_all for k in ("visa", "mastercard", "rupay", "card")) else ("Cash" if "cash" in lower_all else None))
    )
    currency = "INR"

    # Find item table header and summary start
    header_idx: int | None = None
    col_bounds: dict[str, tuple[float, float]] = {}
    for i, ln in enumerate(lines):
        words_low = set(re.findall(r"[a-z]+", ln.lower()))
        if len(words_low & _HEADER_WORDS) >= 2:
            header_idx = i
            if layout_lines and i < len(layout_lines):
                col_bounds = _detect_column_bounds(layout_lines[i].get("words", []))
            break
    _ = col_bounds

    summary_start = len(lines)
    for i, ln in enumerate(lines):
        if header_idx is not None and i <= header_idx:
            continue
        cls = classify_summary_label(ln)
        if cls in {"SUBTOTAL", "CGST", "SGST", "IGST", "VAT", "CESS", "GST", "SERVICE_CHARGE", "ROUND_OFF", "GRAND_TOTAL"}:
            summary_start = i
            break

    # Extract items
    items_start = (header_idx + 1) if header_idx is not None else min(1, len(lines))
    items: list[dict[str, Any]] = []
    pending_name: str | None = None
    for ln in lines[items_start:summary_start]:
        parsed_item, pending_name = _parse_item_line(ln, pending_name=pending_name)
        if parsed_item:
            items.append(parsed_item)

    # Extract summary lines
    subtotal: float | None = None
    discounts = 0.0
    charges = {"service_charge": 0.0, "delivery": 0.0, "packing": 0.0}
    taxes: list[dict[str, Any]] = []
    round_off = 0.0
    total_candidates: list[float] = []
    amount_paid: float | None = None
    change_returned: float | None = None
    balance_due: float | None = None

    for ln in lines[summary_start:]:
        cls = classify_summary_label(ln)
        if not cls:
            continue
        rate_m = re.search(r"(\d+(?:\.\d+)?)\s*%", ln)
        tax_rate = float(rate_m.group(1)) if rate_m else None
        amt = _extract_rightmost_money(ln, allow_negative=(cls in {"DISCOUNT", "ROUND_OFF"}))
        if amt is None:
            continue

        if cls == "SUBTOTAL":
            subtotal = abs(amt)
        elif cls == "DISCOUNT":
            discounts += abs(amt)
        elif cls in {"CGST", "SGST", "IGST", "VAT", "CESS", "GST"}:
            if abs(amt) > 0:
                taxes.append({
                    "type": cls,
                    "rate": _clean_num(tax_rate) if tax_rate is not None else None,
                    "amount": _clean_num(abs(amt)),
                })
        elif cls == "SERVICE_CHARGE":
            charges["service_charge"] += abs(amt)
        elif cls == "DELIVERY":
            charges["delivery"] += abs(amt)
        elif cls == "PACKING":
            charges["packing"] += abs(amt)
        elif cls == "ROUND_OFF":
            round_off = round(amt, 2)
        elif cls == "GRAND_TOTAL":
            if amt > 0:
                total_candidates.append(round(amt, 2))
        elif cls == "PAID":
            amount_paid = round(abs(amt), 2)
        elif cls == "CHANGE":
            change_returned = round(abs(amt), 2)
        elif cls == "BALANCE_DUE":
            balance_due = round(abs(amt), 2)

    items_sum = round(sum(it["amount"] for it in items), 2) if items else None
    if subtotal is None and items_sum is not None:
        subtotal = items_sum

    total_tax = round(sum(t["amount"] for t in taxes), 2)
    charges_total = round(sum(charges.values()), 2)

    # Arithmetic validation
    expected_total: float | None = None
    if subtotal is not None:
        tax_add = 0.0 if tax_inclusive else total_tax
        expected_total = round(subtotal - discounts + charges_total + tax_add, 2)

    grand_total: float = 0.0
    total_source = "extracted"
    review_reasons: list[str] = []

    if total_candidates:
        if expected_total is not None:
            fitting = [c for c in total_candidates if abs(c - expected_total) <= 1.0]
            grand_total = fitting[-1] if fitting else total_candidates[-1]
        else:
            grand_total = total_candidates[-1]
    elif expected_total is not None and expected_total > 0:
        grand_total = expected_total
        total_source = "calculated"
        review_reasons.append("Grand total was missing and calculated from subtotal/taxes")
    else:
        review_reasons.append("Could not detect grand total")

    if expected_total is not None and grand_total > 0:
        diff = round(grand_total - expected_total, 2)
        if abs(diff) <= 1.0:
            if round_off == 0.0:
                round_off = diff
        else:
            review_reasons.append(
                f"Arithmetic mismatch: expected {expected_total:.2f} vs extracted {grand_total:.2f}"
            )

    if items_sum is not None and subtotal is not None and abs(items_sum - subtotal) > 1.0:
        review_reasons.append(f"Items sum ({items_sum:.2f}) differs from subtotal ({subtotal:.2f})")
    if date_ambiguous:
        review_reasons.append("Date format dd/mm vs mm/dd is ambiguous — please verify")
    if meta["merchant"] == "Unknown Store":
        review_reasons.append("Merchant name could not be confidently detected")

    # Optional AI cross-check (off by default, requires explicit consent)
    ai_cross_check = None
    if use_ai and ai_client.is_configured() and raw_text:
        ai_res = ai_client.call_json(
            "Parse this receipt OCR text into JSON: "
            '{"merchant": string, "grand_total": number|null, "total_tax": number|null, "category": string|null}.',
            raw_text[:2000],
            max_tokens=220,
        )
        if ai_res:
            ai_total = ai_res.get("grand_total")
            if ai_total is not None:
                try:
                    ai_t = float(ai_total)
                    agrees = abs(ai_t - grand_total) <= 1.0 or (expected_total is not None and abs(ai_t - expected_total) <= 1.0)
                    if not agrees and grand_total > 0:
                        ai_cross_check = {
                            "field": "grand_total",
                            "rule_value": grand_total,
                            "ai_value": ai_t,
                        }
                        review_reasons.append("Rules and AI disagree on grand total — choose one")
                    elif grand_total <= 0 and agrees:
                        grand_total = ai_t
                except (ValueError, TypeError):
                    pass
            if meta["merchant"] == "Unknown Store" and ai_res.get("merchant"):
                meta["merchant"] = str(ai_res["merchant"])[:160]

    cgst_sum = round(sum(t["amount"] for t in taxes if t["type"] == "CGST"), 2)
    sgst_sum = round(sum(t["amount"] for t in taxes if t["type"] == "SGST"), 2)

    conf = {
        "merchant": 0.9 if meta["merchant"] != "Unknown Store" else 0.3,
        "date": 0.9 if (has_date and not date_ambiguous) else (0.55 if date_ambiguous else 0.4),
        "grand_total": 0.95 if (grand_total > 0 and not any("mismatch" in r.lower() or "missing" in r.lower() for r in review_reasons)) else 0.45,
        "total_tax": 0.9 if (taxes or tax_inclusive) else 0.6,
        "items": 0.85 if items else 0.4,
    }
    needs_review = bool(review_reasons) or min(conf["merchant"], conf["grand_total"]) < 0.7

    return {
        "merchant": meta["merchant"],
        "address": meta["address"],
        "gstin": meta["gstin"],
        "phone": meta["phone"],
        "bill_no": meta["bill_no"],
        "table_no": meta["table_no"],
        "date": date_iso,
        "time": time_str,
        "currency": currency,
        "payment_method": payment_method,
        "items": items,
        "subtotal": _clean_num(subtotal) if subtotal is not None else None,
        "discounts": _clean_num(discounts),
        "charges": {k: _clean_num(v) for k, v in charges.items()},
        "taxes": taxes,
        "total_tax": _clean_num(total_tax),
        "round_off": _clean_num(round_off),
        "grand_total": _clean_num(grand_total),
        "amount_paid": _clean_num(amount_paid) if amount_paid is not None else None,
        "change_returned": _clean_num(change_returned) if change_returned is not None else None,
        "balance_due": _clean_num(balance_due) if balance_due is not None else None,
        "tax_inclusive": tax_inclusive,
        "category": None,  # filled by caller with user's categorizer
        "confidence": conf,
        "needs_review": needs_review,
        "review_reasons": review_reasons,
        "raw_text": raw_text,
        "total_source": total_source,
        "ai_cross_check": ai_cross_check,
        # Backward-compatible aliases
        "shop_name": meta["merchant"],
        "total_amount": _clean_num(grand_total),
        "tax_amount": _clean_num(total_tax),
        "gst_amount": _clean_num(total_tax),
        "cgst_amount": _clean_num(cgst_sum),
        "sgst_amount": _clean_num(sgst_sum),
        "bill_date": date_iso,
    }

