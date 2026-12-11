import re
from datetime import date, datetime

from sqlalchemy.orm import Session

from models import SmsTransactionQueue, Transaction
from ml.predictor import predict_sms_fields
from modules.ai_client import ai_client
from modules.auto_categorizer import (
    categorize_merchant,
    normalize_merchant,
    save_merchant_rule,
)
from modules.friend_ledger import match_ledger_rule

PRIVACY_POLICY_TEXT = (
    "PayPilot requests SMS read permission only to detect bank, card, and UPI transaction alerts "
    "so your expenses can be logged automatically. Android's SMS permission grants access to the inbox "
    "at the OS level, so PayPilot filters every message on your device first by recognised bank sender IDs "
    "(such as HDFCBK, SBIINB, ICICIB, AXISBK, KOTAKB) and immediately ignores all personal chats, OTPs, "
    "and promotional messages without storing or uploading them. Phone numbers, full card/account numbers, "
    "links, and account balances are redacted before any data leaves your device."
)

KNOWN_SENDER_HEADERS = {
    "HDFCBK",
    "SBIINB",
    "SBIUPI",
    "SBICRD",
    "ICICIB",
    "AXISBK",
    "KOTAKB",
    "PNBSMS",
    "YESBNK",
    "PAYTM",
    "PYTM",
    "INDUSB",
    "BOIIND",
    "CANBNK",
    "UNIONB",
    "IDFCFB",
    "FEDBNK",
    "BOBSMS",
    "RBLBNK",
    "AMEXIN",
    "CITIIN",
    "SCBANK",
    "GPAY",
    "PHONEPE",
    "PHONPE",
    "AMAZON",
}

PROMO_PHRASES = [
    "pre-approved",
    "pre approved",
    "apply now",
    "exclusive offer",
    "personal loan",
    "instant loan",
    "credit card offer",
    "win cash",
    "click here",
    "claim now",
    "get rs",
    "upto 50%",
    "limited period",
    "kyc update",
    "reward points expiring",
]

COMPLETED_TX_WORDS = re.compile(
    r"\b(debited|credited|spent|paid|sent|withdrawn|transferred|received|deducted|purchase)\b",
    re.IGNORECASE,
)


def parse_sender_id(sender_id: str) -> tuple[bool, str, str | None]:
    """
    Parse TRAI sender format like 'AX-HDFCBK-S' or 'HDFCBK'.
    Returns (is_allowed, normalized_header, suffix).
    Rejects empty senders, unknown senders, and '-P' promotional senders.
    """
    raw = (sender_id or "").strip().upper()
    if not raw:
        return (False, "", None)

    # TRAI format: 2-char operator prefix + '-' + header + optional '-' + suffix
    m = re.match(r"^(?:[A-Z0-9]{2}-)?([A-Z0-9]{3,12})(?:-([A-Z]))?$", raw)
    if not m:
        return (False, raw, None)

    header = m.group(1)
    suffix = m.group(2)

    if suffix == "P":
        return (False, header, suffix)

    if header not in KNOWN_SENDER_HEADERS:
        return (False, header, suffix)

    return (True, header, suffix)


def is_otp_or_promo(message: str) -> tuple[bool, str | None]:
    """
    Skip OTP messages and promotional messages,
    but NEVER skip real debit/credit alerts that merely end with 'Do not share OTP'.
    """
    text = (message or "").strip()
    lower = text.lower()

    # Promo check
    for phrase in PROMO_PHRASES:
        if phrase in lower:
            return (True, "promotional_message")

    # OTP value check (e.g. "123456 is your OTP", "OTP is 123456", "OTP: 482910")
    has_otp_code = bool(
        re.search(r"\b\d{4,8}\s+is\s+(?:your\s+)?otp\b", lower)
        or re.search(r"\botp\s*(?:is|:|-)\s*\d{4,8}\b", lower)
        or re.search(r"\bone\s+time\s+password\s*(?:is|:)\s*\d{4,8}\b", lower)
    )
    if has_otp_code:
        return (True, "otp_message")

    # OTP wording without any completed transaction verb
    if "otp" in lower and not COMPLETED_TX_WORDS.search(text):
        return (True, "otp_without_transaction")

    return (False, None)


def redact_sensitive_text(message: str, strip_reference: bool = False) -> str:
    """Redact phone numbers, 13-19 digit card/account numbers, URLs, and balances."""
    text = message or ""
    # Links / URLs
    text = re.sub(r"https?://\S+|www\.\S+", "[LINK]", text, flags=re.IGNORECASE)
    # Balances (Avl Bal / Available Balance / Bal)
    text = re.sub(
        r"(?:avl\.?\s*bal(?:ance)?|available\s+bal(?:ance)?|bal(?:ance)?)\s*(?:is|:)?\s*(?:rs\.?|inr|₹)?\s*[\d,]+(?:\.\d{1,2})?",
        "[BAL_REDACTED]",
        text,
        flags=re.IGNORECASE,
    )
    # 13 to 19 digit card/account numbers
    text = re.sub(r"\b\d{13,19}\b", "[NUM_REDACTED]", text)
    # Indian phone numbers (+91 or 10 digits starting 6-9)
    text = re.sub(r"(?:\+91[\-\s]?[6-9]\d{9}|(?<!\d)[6-9]\d{9})(?!\d)", "[PHONE]", text)
    if strip_reference:
        text = re.sub(
            r"(?:ref(?:\s*no)?|utr|upi\s*ref|rrn)\s*(?:no\.?|id|:|#)?\s*[A-Za-z0-9]{6,22}",
            "[REF_REDACTED]",
            text,
            flags=re.IGNORECASE,
        )
    return text


def _extract_amount(text: str) -> float | None:
    # Strip balance clauses first so Avl Bal is never picked as transaction amount
    cleaned = re.sub(
        r"(?:avl\.?\s*bal(?:ance)?|available\s+bal(?:ance)?|bal(?:ance)?)\s*(?:is|:)?\s*(?:rs\.?|inr|₹)?\s*[\d,]+(?:\.\d{1,2})?",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    # Prefer amount directly adjacent to action verb or currency symbol
    patterns = [
        r"(?:debited|credited|spent|paid|sent|withdrawn|deducted|received)\s+(?:by\s+|with\s+|for\s+|of\s+)?(?:rs\.?|inr|₹)\s*([\d,]+(?:\.\d{1,2})?)",
        r"(?:rs\.?|inr|₹)\s*([\d,]+(?:\.\d{1,2})?)\s+(?:has\s+been\s+|is\s+)?(?:debited|credited|spent|paid|sent|withdrawn|deducted|received)",
        r"(?:rs\.?|inr|₹)\s*([\d,]+(?:\.\d{1,2})?)",
    ]
    for pat in patterns:
        m = re.search(pat, cleaned, re.IGNORECASE)
        if m:
            try:
                val = float(m.group(1).replace(",", ""))
                if val > 0:
                    return val
            except ValueError:
                continue
    return None


def _extract_direction(text: str) -> str | None:
    """First action word wins: 'debited ... SWIGGY credited' -> DEBIT."""
    m = re.search(
        r"\b(debited|spent|paid|sent|withdrawn|deducted|purchase|credited|received|deposited|refunded)\b",
        text,
        re.IGNORECASE,
    )
    if not m:
        return None
    word = m.group(1).lower()
    if word in {"credited", "received", "deposited", "refunded"}:
        return "CREDIT"
    return "DEBIT"


def _extract_date(text: str, fallback_date: date | None = None) -> tuple[date, bool]:
    today = date.today()
    patterns = [
        (r"\b(\d{2}-\d{2}-\d{2})\b", "%d-%m-%y"),
        (r"\b(\d{2}-\d{2}-\d{4})\b", "%d-%m-%Y"),
        (r"\b(\d{2}/\d{2}/\d{2})\b", "%d/%m/%y"),
        (r"\b(\d{2}/\d{2}/\d{4})\b", "%d/%m/%Y"),
        (r"\b(\d{2}[A-Za-z]{3}\d{2})\b", "%d%b%y"),
        (r"\b(\d{2}-[A-Za-z]{3}-\d{4})\b", "%d-%b-%Y"),
        (r"\b(\d{2}-[A-Za-z]{3}-\d{2})\b", "%d-%b-%y"),
        (r"\b(\d{4}-\d{2}-\d{2})\b", "%Y-%m-%d"),
    ]
    for pat, fmt in patterns:
        m = re.search(pat, text)
        if m:
            try:
                parsed = datetime.strptime(m.group(1), fmt).date()
                if parsed <= today:
                    return parsed, True
            except ValueError:
                continue
    return (fallback_date or today), False


def _clean_vpa(vpa: str) -> str:
    handle = vpa.split("@")[0].strip()
    if re.fullmatch(r"\d{8,12}", handle):
        return "UPI Transfer"
    cleaned = re.sub(r"[._-]+", " ", handle).strip()
    return cleaned.title() if cleaned else "UPI Transfer"


def _extract_merchant(text: str) -> tuple[str, bool]:
    # 1. UPI VPA
    vpa_m = re.search(r"\b([A-Za-z0-9._-]+@[A-Za-z0-9]+)\b", text)
    if vpa_m:
        return (_clean_vpa(vpa_m.group(1)), True)

    # 2. Explicit merchant prepositions
    patterns = [
        r"(?:to|at|towards|by|from)\s+([A-Z][A-Za-z0-9 &._'-]{1,40}?)(?=\s+(?:on|via|ref|utr|upi|avl|bal|if|not|\.|,|;|$))",
        r"(?:info[:\s]+UPI/[A-Z]+/\d+/)([A-Za-z0-9 &._'-]{2,35})",
        r"(?:VPA\s+)([A-Za-z0-9._-]+)",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            cand = re.sub(r"\s+", " ", m.group(1)).strip(" .,-:;")
            if cand and cand.lower() not in {
                "your",
                "account",
                "a/c",
                "ac",
                "upi",
                "card",
                "bank",
            }:
                return (cand.title(), True)

    return ("Unknown", False)


def _extract_account_mask(text: str) -> str | None:
    m = re.search(
        r"(?:a/c|ac|account|card)\s*(?:no\.?|ending|xx|x|\*)?\s*[xX*]*(\d{4})\b",
        text,
        re.IGNORECASE,
    )
    if m:
        return f"XX{m.group(1)}"
    return None


def _extract_reference(text: str) -> str | None:
    m = re.search(
        r"(?:ref(?:\s*no\.?)?|utr|upi\s*ref|rrn)\s*(?:no\.?|id|:|#)?\s*([A-Za-z0-9]{6,22})\b",
        text,
        re.IGNORECASE,
    )
    if m:
        return m.group(1)
    return None


def _amount_in_original(amount: float, original_text: str) -> bool:
    """Verify any AI-returned amount literally appears in the original message."""
    raw_nums = re.findall(r"[\d,]+(?:\.\d{1,2})?", original_text)
    for num_str in raw_nums:
        try:
            if abs(float(num_str.replace(",", "")) - float(amount)) < 0.01:
                return True
        except ValueError:
            continue
    return False


def parse_sms_message(
    sender_id: str,
    message: str,
    received_at: datetime | None = None,
) -> dict:
    """Parse a single SMS using sender gate -> OTP/promo gate -> regex -> AI fallback."""
    allowed, norm_sender, _suffix = parse_sender_id(sender_id)
    if not allowed:
        return {
            "accepted": False,
            "skip_reason": "unrecognized_or_promotional_sender",
            "sender_id": norm_sender or sender_id,
        }

    skip, skip_reason = is_otp_or_promo(message)
    if skip:
        return {
            "accepted": False,
            "skip_reason": skip_reason,
            "sender_id": norm_sender,
        }

    redacted = redact_sensitive_text(message, strip_reference=False)
    amount = _extract_amount(message)
    tx_type = _extract_direction(message)
    tx_date, has_date = _extract_date(
        message, fallback_date=received_at.date() if received_at else None
    )
    merchant, has_merchant = _extract_merchant(message)
    account_mask = _extract_account_mask(message)
    reference_id = _extract_reference(message)

    confidence = 0.0
    if amount is not None:
        confidence += 0.50
    if tx_type is not None:
        confidence += 0.15
    if has_merchant and merchant not in {"Unknown", "UPI Transfer"}:
        confidence += 0.15
    if account_mask:
        confidence += 0.05
    if has_date:
        confidence += 0.05
    if reference_id:
        confidence += 0.10

    used_ai = False
    used_ml = False
    extraction_source = "REGEX"
    reasons: list[str] = []

    if amount is None or confidence < 0.8 or not has_merchant or tx_type is None:
        # 1) On-device ML fallback on redacted text
        ml_text = redact_sensitive_text(message, strip_reference=True)
        ml_res = predict_sms_fields(ml_text)
        ml_usable = False
        if ml_res:
            ml_amt = ml_res.get("amount")
            if ml_amt is not None and _amount_in_original(ml_amt, message):
                if amount is None:
                    amount = float(ml_amt)
                    ml_usable = True
            if tx_type is None and ml_res.get("tx_type"):
                tx_type = ml_res["tx_type"]
                ml_usable = True
            if (not has_merchant or merchant in {"Unknown", "UPI Transfer"}) and ml_res.get("merchant"):
                cand_m = str(ml_res["merchant"]).strip()[:180]
                if cand_m.lower() not in {"unknown", ""}:
                    merchant = cand_m
                    has_merchant = True
                    ml_usable = True
            if not account_mask and ml_res.get("account_mask"):
                account_mask = ml_res["account_mask"]
                ml_usable = True
            if not reference_id and ml_res.get("reference_id"):
                reference_id = ml_res["reference_id"]
                ml_usable = True

            if ml_usable:
                used_ml = True
                extraction_source = "ML_MODEL"
                confidence = min(0.78, float(ml_res.get("confidence", 0.72)))

        # 2) External AI fallback ONLY if ML was unusable (missing model or incomplete core fields)
        ml_complete = used_ml and amount is not None and has_merchant
        if not ml_complete and ai_client.is_configured():
            ai_res = ai_client.call_json(
                "Extract transaction details from an Indian bank SMS. "
                'Return ONLY JSON: {"is_transaction": bool, "amount": number|null, '
                '"type": "DEBIT"|"CREDIT", "merchant": string, "date": "YYYY-MM-DD"|null, "confidence": number}.',
                ml_text,
                max_tokens=160,
            )
            if (
                ai_res
                and ai_res.get("is_transaction")
                and ai_res.get("amount") is not None
            ):
                try:
                    ai_amt = float(ai_res["amount"])
                    if _amount_in_original(ai_amt, message):
                        amount = amount or ai_amt
                        tx_type = tx_type or (
                            "CREDIT"
                            if str(ai_res.get("type", "")).upper() == "CREDIT"
                            else "DEBIT"
                        )
                        if not has_merchant and ai_res.get("merchant"):
                            merchant = str(ai_res["merchant"]).strip()[:180]
                            has_merchant = merchant.lower() not in {"unknown", ""}
                        confidence = min(0.85, float(ai_res.get("confidence", 0.75)))
                        used_ai = True
                        extraction_source = "EXTERNAL_AI"
                except (ValueError, TypeError):
                    pass

        # 3) Offline heuristic fallback
        if not used_ml and not used_ai:
            extraction_source = "HEURISTIC"
            if amount is None:
                reasons.append("couldn't extract transaction amount")

    if not has_merchant or merchant in {"Unknown", "UPI Transfer"}:
        reasons.append("couldn't find who was paid")
    if tx_type is None:
        tx_type = "DEBIT"
        reasons.append("unclear whether debit or credit")
    if used_ml:
        reasons.append("Read by on-device model — please confirm")
    elif used_ai:
        reasons.append("parsed with AI fallback — please confirm")
    if confidence < 0.8 and not reasons:
        reasons.append("low extraction confidence")

    needs_confirmation = (
        used_ml
        or used_ai
        or confidence < 0.8
        or not has_merchant
        or merchant in {"Unknown", "UPI Transfer"}
        or amount is None
    )

    payment_method = (
        "UPI"
        if "upi" in message.lower() or "@" in message
        else ("Card" if "card" in message.lower() else "Bank Transfer")
    )

    return {
        "accepted": True,
        "sender_id": norm_sender,
        "redacted_message": redacted,
        "amount": amount,
        "tx_type": tx_type,
        "merchant": merchant,
        "payment_method": payment_method,
        "transaction_date": tx_date,
        "account_mask": account_mask,
        "reference_id": reference_id,
        "confidence": round(confidence, 2),
        "needs_confirmation": needs_confirmation,
        "review_reason": "; ".join(reasons) if reasons else None,
        "used_ai": used_ai,
        "used_ml": used_ml,
        "extraction_source": extraction_source,
    }


def _check_duplicate(
    db: Session,
    user_id: int,
    parsed: dict,
) -> tuple[str, str | None]:
    """
    Returns ('skip' | 'suspect' | 'ok', reason).
    Checked in order:
      1. Same reference_id -> skip
      2. Identical redacted message text (including REJECTED) -> skip
      3. Same amount + merchant + date against entries with no reference_id -> skip
      4. Same amount + date at a different merchant -> suspect (needs confirmation)
    Two purchases with different reference_ids are NEVER merged.
    """
    ref_id = parsed.get("reference_id")
    redacted = parsed.get("redacted_message")
    amount = parsed.get("amount")
    merchant = parsed.get("merchant") or ""
    tx_date = parsed.get("transaction_date")

    if ref_id:
        tx_hit = (
            db.query(Transaction.id)
            .filter(Transaction.user_id == user_id, Transaction.reference_id == ref_id)
            .first()
        )
        q_hit = (
            db.query(SmsTransactionQueue.id)
            .filter(
                SmsTransactionQueue.user_id == user_id,
                SmsTransactionQueue.reference_id == ref_id,
            )
            .first()
        )
        if tx_hit or q_hit:
            return ("skip", "duplicate_reference_id")

    if redacted:
        msg_hit = (
            db.query(SmsTransactionQueue.id)
            .filter(
                SmsTransactionQueue.user_id == user_id,
                SmsTransactionQueue.raw_message == redacted,
            )
            .first()
        )
        if msg_hit:
            return ("skip", "duplicate_message_text")

    if amount is not None and tx_date is not None:
        same_day_txs = (
            db.query(Transaction)
            .filter(
                Transaction.user_id == user_id,
                Transaction.transaction_date == tx_date,
                Transaction.amount == amount,
            )
            .all()
        )
        norm_m = normalize_merchant(merchant)
        for tx in same_day_txs:
            # Never merge two genuinely different purchases that have different reference IDs
            if ref_id and tx.reference_id and ref_id != tx.reference_id:
                continue
            if (
                not tx.reference_id
                and not ref_id
                and normalize_merchant(tx.merchant) == norm_m
            ):
                return ("skip", "duplicate_same_day_merchant_amount")
            if normalize_merchant(tx.merchant) != norm_m:
                return (
                    "suspect",
                    "Possible duplicate: same amount spent today at another merchant",
                )

    return ("ok", None)


def process_and_store_sms(
    db: Session,
    user_id: int,
    sender_id: str,
    message: str,
    received_at: datetime | None = None,
) -> dict:
    parsed = parse_sms_message(sender_id, message, received_at=received_at)
    if not parsed["accepted"]:
        return {"status": "skipped", "reason": parsed["skip_reason"]}

    dup_status, dup_reason = _check_duplicate(db, user_id, parsed)
    if dup_status == "skip":
        return {"status": "duplicate_skipped", "reason": dup_reason}

    if dup_status == "suspect":
        parsed["needs_confirmation"] = True
        parsed["review_reason"] = (
            f"{parsed['review_reason']}; {dup_reason}"
            if parsed.get("review_reason")
            else dup_reason
        )

    category = categorize_merchant(
        db,
        user_id,
        parsed["merchant"],
        amount=parsed["amount"],
        tx_type=parsed["tx_type"],
    )

    matched_rule, rule_ambiguous = match_ledger_rule(
        db,
        user_id,
        parsed["merchant"],
        raw_message=parsed["redacted_message"],
    )
    if rule_ambiguous:
        parsed["needs_confirmation"] = True
        reason = "multiple ledger rules matched — please confirm owner"
        parsed["review_reason"] = (
            f"{parsed['review_reason']}; {reason}"
            if parsed.get("review_reason")
            else reason
        )

    if not parsed["needs_confirmation"] and parsed["amount"] is not None:
        tx = Transaction(
            user_id=user_id,
            amount=parsed["amount"],
            category="Income" if parsed["tx_type"] == "CREDIT" else category,
            merchant=parsed["merchant"],
            payment_method=parsed["payment_method"],
            transaction_date=parsed["transaction_date"],
            notes=f"Auto-imported from SMS ({parsed['sender_id']})",
            tx_type=parsed["tx_type"],
            reference_id=parsed["reference_id"],
            owner_type=matched_rule.owner_type if matched_rule else None,
            ledger_person_id=matched_rule.ledger_person_id if matched_rule else None,
            split_percent=matched_rule.split_percent if matched_rule else 50.0,
        )
        db.add(tx)
        # Also record redacted message in queue as CONFIRMED to prevent re-importing identical text
        q = SmsTransactionQueue(
            user_id=user_id,
            sender_id=parsed["sender_id"],
            raw_message=parsed["redacted_message"],
            amount=parsed["amount"],
            tx_type=parsed["tx_type"],
            merchant=parsed["merchant"],
            category=tx.category,
            payment_method=parsed["payment_method"],
            reference_id=parsed["reference_id"],
            account_mask=parsed["account_mask"],
            status="CONFIRMED",
            needs_confirmation=False,
            transaction_date=parsed["transaction_date"],
            review_reason=None,
            extraction_source=parsed.get("extraction_source"),
        )
        db.add(q)
        db.commit()
        db.refresh(tx)
        return {"status": "saved", "transaction_id": tx.id, "category": tx.category}

    q = SmsTransactionQueue(
        user_id=user_id,
        sender_id=parsed["sender_id"],
        raw_message=parsed["redacted_message"],
        amount=parsed["amount"],
        tx_type=parsed["tx_type"],
        merchant=parsed["merchant"],
        category=category,
        payment_method=parsed["payment_method"],
        reference_id=parsed["reference_id"],
        account_mask=parsed["account_mask"],
        status="PENDING",
        needs_confirmation=True,
        transaction_date=parsed["transaction_date"],
        review_reason=parsed["review_reason"],
        extraction_source=parsed.get("extraction_source"),
    )
    db.add(q)
    db.commit()
    db.refresh(q)
    return {
        "status": "pending_review",
        "queue_id": q.id,
        "review_reason": q.review_reason,
    }


def confirm_sms_item(
    db: Session,
    user_id: int,
    queue_id: int,
    merchant: str | None = None,
    amount: float | None = None,
    category: str | None = None,
    tx_type: str | None = None,
    payment_method: str | None = None,
) -> Transaction:
    item = (
        db.query(SmsTransactionQueue)
        .filter(
            SmsTransactionQueue.id == queue_id, SmsTransactionQueue.user_id == user_id
        )
        .first()
    )
    if not item:
        raise ValueError("SMS queue item not found.")
    if item.status != "PENDING":
        raise ValueError(f"Cannot confirm item with status {item.status}.")

    final_merchant = (merchant or item.merchant or "Unknown").strip()
    final_amount = amount if amount is not None else item.amount
    if final_amount is None or final_amount <= 0:
        raise ValueError("Valid amount is required to confirm transaction.")

    final_type = (tx_type or item.tx_type or "DEBIT").upper()
    final_category = (
        "Income"
        if final_type == "CREDIT"
        else (
            category
            or item.category
            or categorize_merchant(
                db, user_id, final_merchant, final_amount, final_type
            )
        )
    )
    final_method = payment_method or item.payment_method or "UPI"

    # Learn merchant rule if user changed category
    if category and category != item.category and final_type != "CREDIT":
        save_merchant_rule(
            db, user_id, final_merchant, final_category, apply_to_existing=False
        )

    tx = Transaction(
        user_id=user_id,
        amount=final_amount,
        category=final_category,
        merchant=final_merchant,
        payment_method=final_method,
        transaction_date=item.transaction_date or date.today(),
        notes=f"Confirmed from SMS ({item.sender_id})",
        tx_type=final_type,
        reference_id=item.reference_id,
    )
    db.add(tx)
    item.status = "CONFIRMED"
    item.needs_confirmation = False
    item.merchant = final_merchant
    item.amount = final_amount
    item.category = final_category
    db.commit()
    db.refresh(tx)
    return tx


def reject_sms_item(db: Session, user_id: int, queue_id: int) -> SmsTransactionQueue:
    item = (
        db.query(SmsTransactionQueue)
        .filter(
            SmsTransactionQueue.id == queue_id, SmsTransactionQueue.user_id == user_id
        )
        .first()
    )
    if not item:
        raise ValueError("SMS queue item not found.")
    if item.status != "PENDING":
        raise ValueError(f"Cannot reject item with status {item.status}.")
    item.status = "REJECTED"
    item.needs_confirmation = False
    db.commit()
    db.refresh(item)
    return item
