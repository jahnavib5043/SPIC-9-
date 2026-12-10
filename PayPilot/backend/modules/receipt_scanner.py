import re
from datetime import date, datetime
from typing import Any

from sqlalchemy.orm import Session

from models import Receipt, Transaction
from modules.ai_client import ai_client
from modules.auto_categorizer import categorize_merchant


def parse_receipt_text(ocr_text: str) -> dict[str, Any]:
    """Extract shop name, bill date, total, tax (GST) and line items from OCR text."""
    lines = [ln.strip() for ln in (ocr_text or "").splitlines() if ln.strip()]
    shop_name = lines[0][:120] if lines else "Unknown Store"

    # Extract date
    bill_date: date | None = None
    for pat, fmt in [
        (r"\b(\d{2}-\d{2}-\d{4})\b", "%d-%m-%Y"),
        (r"\b(\d{2}/\d{2}/\d{4})\b", "%d/%m/%Y"),
        (r"\b(\d{4}-\d{2}-\d{2})\b", "%Y-%m-%d"),
        (r"\b(\d{2}-\d{2}-\d{2})\b", "%d-%m-%y"),
    ]:
        m = re.search(pat, ocr_text or "")
        if m:
            try:
                bill_date = datetime.strptime(m.group(1), fmt).date()
                break
            except ValueError:
                continue

    # Extract GST / Tax
    tax_amount = 0.0
    tax_m = re.search(
        r"(?:gst|cgst\s*\+?\s*sgst|tax|vat)\s*(?:@?\s*\d+%?)?\s*[:\-]?\s*(?:rs\.?|inr|₹)?\s*([\d,]+(?:\.\d{1,2})?)",
        ocr_text or "",
        re.IGNORECASE,
    )
    if tax_m:
        try:
            tax_amount = float(tax_m.group(1).replace(",", ""))
        except ValueError:
            pass

    # Extract Total
    total_amount = 0.0
    total_m = re.search(
        r"(?:grand\s+total|net\s+amount|total\s+payable|total)\s*[:\-]?\s*(?:rs\.?|inr|₹)?\s*([\d,]+(?:\.\d{1,2})?)",
        ocr_text or "",
        re.IGNORECASE,
    )
    if total_m:
        try:
            total_amount = float(total_m.group(1).replace(",", ""))
        except ValueError:
            pass

    # Extract line items (e.g. "Masala Dosa  180.00" or "2 x Coffee  240")
    items: list[dict[str, Any]] = []
    for ln in lines[1:]:
        if re.search(
            r"\b(total|gst|tax|subtotal|discount|change|cash|upi|date|bill)\b",
            ln,
            re.IGNORECASE,
        ):
            continue
        im = re.match(
            r"^([A-Za-z0-9 &._'-]{2,50}?)\s+(?:rs\.?|inr|₹)?\s*([\d,]+(?:\.\d{1,2})?)$",
            ln,
            re.IGNORECASE,
        )
        if im:
            try:
                price = float(im.group(2).replace(",", ""))
                if price > 0:
                    items.append({"name": im.group(1).strip(), "amount": price})
            except ValueError:
                continue

    if total_amount <= 0 and items:
        total_amount = round(sum(i["amount"] for i in items) + tax_amount, 2)

    if ai_client.is_configured() and (total_amount <= 0 or not items) and ocr_text:
        ai_res = ai_client.call_json(
            "Parse Indian receipt OCR text. Return ONLY JSON: "
            '{"shop_name": string, "total_amount": number, "tax_amount": number, "bill_date": "YYYY-MM-DD"|null, "items": [{"name": string, "amount": number}]}.',
            ocr_text[:2000],
            max_tokens=300,
        )
        if ai_res:
            shop_name = str(ai_res.get("shop_name") or shop_name)[:120]
            if total_amount <= 0 and ai_res.get("total_amount"):
                total_amount = float(ai_res["total_amount"])
            if tax_amount <= 0 and ai_res.get("tax_amount"):
                tax_amount = float(ai_res["tax_amount"])
            if not items and isinstance(ai_res.get("items"), list):
                items = ai_res["items"]

    return {
        "shop_name": shop_name,
        "total_amount": round(total_amount, 2),
        "tax_amount": round(tax_amount, 2),
        "bill_date": (bill_date or date.today()).isoformat(),
        "items": items,
    }


def save_approved_receipt(
    db: Session,
    user_id: int,
    shop_name: str,
    total_amount: float,
    tax_amount: float = 0.0,
    bill_date: date | None = None,
    items: list[dict[str, Any]] | None = None,
    category: str | None = None,
    payment_method: str = "UPI",
    image_reference: str | None = None,
) -> tuple[Receipt, Transaction]:
    final_date = bill_date or date.today()
    final_cat = category or categorize_merchant(
        db, user_id, shop_name, amount=total_amount, tx_type="DEBIT"
    )

    receipt = Receipt(
        user_id=user_id,
        shop_name=shop_name,
        total_amount=total_amount,
        tax_amount=tax_amount,
        bill_date=final_date,
        items=items or [],
        image_reference=image_reference,
    )
    db.add(receipt)
    db.flush()

    tx = Transaction(
        user_id=user_id,
        amount=total_amount,
        category=final_cat,
        merchant=shop_name,
        payment_method=payment_method,
        transaction_date=final_date,
        notes=f"Receipt #{receipt.id} (GST/Tax: ₹{tax_amount:.2f})",
        receipt_id=receipt.id,
        tx_type="DEBIT",
    )
    db.add(tx)
    db.commit()
    db.refresh(receipt)
    db.refresh(tx)
    return receipt, tx
