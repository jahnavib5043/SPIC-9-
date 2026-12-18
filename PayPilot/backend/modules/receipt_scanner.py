"""Receipt scanner orchestration: OCR, universal parsing, and user-approved saving with correction learning."""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from models import Receipt, ReceiptCorrection, Transaction
from modules.auto_categorizer import categorize_merchant, save_merchant_rule
from modules.receipt_ocr import run_ocr_with_layout, stitch_receipt_images
from modules.receipt_parser import parse_universal_receipt


def extract_text_from_image(image_bytes: bytes) -> str:
    """Run layout-aware OCR on a single receipt image."""
    return run_ocr_with_layout(image_bytes)["raw_text"]


def scan_receipt_images(image_bytes_list: list[bytes], use_ai: bool = False) -> dict[str, Any]:
    """Stitch one or more receipt images, run OCR with layout, and parse universally."""
    stitched = stitch_receipt_images(image_bytes_list)
    ocr_res = run_ocr_with_layout(stitched)
    parsed = parse_universal_receipt(
        ocr_res["raw_text"],
        layout_lines=ocr_res["lines"],
        use_ai=use_ai,
    )
    parsed["ocr_engine"] = ocr_res.get("engine")
    parsed["ocr_variant"] = ocr_res.get("variant")
    return parsed


def parse_receipt_text(ocr_text: str, use_ai: bool = False) -> dict[str, Any]:
    """Parse OCR text into the universal receipt schema."""
    return parse_universal_receipt(ocr_text, layout_lines=None, use_ai=use_ai)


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
    corrections: list[dict[str, Any]] | None = None,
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
        notes=f"Receipt scan ({len(items or [])} items, tax ₹{tax_amount:.2f})",
        receipt_id=receipt.id,
        tx_type="DEBIT",
    )
    db.add(tx)

    # Learn merchant -> category mapping & log field-level corrections
    if category:
        save_merchant_rule(db, user_id, shop_name, final_cat, apply_to_existing=False)

    for corr in corrections or []:
        field_name = str(corr.get("field_name") or "").strip()
        if not field_name:
            continue
        db.add(
            ReceiptCorrection(
                user_id=user_id,
                receipt_id=receipt.id,
                merchant=shop_name,
                field_name=field_name[:80],
                original_value=str(corr.get("original_value") or ""),
                corrected_value=str(corr.get("corrected_value") or ""),
            )
        )

    db.commit()
    db.refresh(receipt)
    db.refresh(tx)
    return receipt, tx
