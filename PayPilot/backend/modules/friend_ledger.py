from sqlalchemy import func
from sqlalchemy.orm import Session

from models import BankAccount, LedgerPerson, LedgerRule, Transaction

LEDGER_DISCLAIMER = (
    "This is an estimate based on your tagging, not an official bank statement."
)


def effective_user_expense(t: Transaction) -> float:
    """
    Return the amount that counts as the user's own spending.
    - CREDIT transactions never count as spending (0.0).
    - owner_type == 'PERSON' belongs to the friend (0.0).
    - owner_type == 'SHARED' counts only the user's portion: (100 - split_percent)%.
    - owner_type is None or 'MINE' counts 100%.
    """
    if (t.tx_type or "DEBIT").upper() == "CREDIT":
        return 0.0
    owner = (t.owner_type or "MINE").upper()
    if owner == "PERSON":
        return 0.0
    if owner == "SHARED":
        friend_pct = max(
            0.0,
            min(100.0, float(t.split_percent if t.split_percent is not None else 50.0)),
        )
        return round(float(t.amount) * ((100.0 - friend_pct) / 100.0), 2)
    return float(t.amount)


def _friend_share(t: Transaction) -> float:
    owner = (t.owner_type or "MINE").upper()
    if owner == "PERSON":
        return float(t.amount)
    if owner == "SHARED":
        pct = max(
            0.0,
            min(100.0, float(t.split_percent if t.split_percent is not None else 50.0)),
        )
        return round(float(t.amount) * (pct / 100.0), 2)
    return 0.0


def compute_person_balance(db: Session, user_id: int, person: LedgerPerson) -> dict:
    rows = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            Transaction.ledger_person_id == person.id,
            Transaction.transaction_date >= person.opening_date,
            Transaction.owner_type.in_(["PERSON", "SHARED"]),
        )
        .order_by(Transaction.transaction_date.asc(), Transaction.id.asc())
        .all()
    )

    running = float(person.opening_balance or 0.0)
    total_credits = 0.0
    total_debits = 0.0
    overdraft_warning: str | None = None
    ledger_txs: list[dict] = []

    for t in rows:
        share = _friend_share(t)
        is_credit = (t.tx_type or "DEBIT").upper() == "CREDIT"
        if is_credit:
            running += share
            total_credits += share
        else:
            if share > running >= 0:
                overdraft_warning = (
                    f"Transfer/spend of ₹{share:,.2f} on {t.transaction_date.isoformat()} "
                    f"exceeds {person.name}'s available balance."
                )
            running -= share
            total_debits += share

        ledger_txs.append(
            {
                "id": t.id,
                "transaction_date": t.transaction_date.isoformat(),
                "merchant": t.merchant,
                "tx_type": t.tx_type or "DEBIT",
                "owner_type": t.owner_type,
                "split_percent": t.split_percent,
                "total_amount": round(float(t.amount), 2),
                "friend_amount": round(share, 2),
                "running_balance": round(running, 2),
            }
        )

    return {
        "id": person.id,
        "name": person.name,
        "opening_balance": round(float(person.opening_balance or 0.0), 2),
        "opening_date": person.opening_date.isoformat(),
        "total_credits": round(total_credits, 2),
        "total_debits": round(total_debits, 2),
        "balance": round(running, 2),
        "overdraft_warning": overdraft_warning,
        "transactions": list(reversed(ledger_txs)),
    }


def compute_ledger_summary(db: Session, user_id: int) -> dict:
    bank_balance = float(
        db.query(func.coalesce(func.sum(BankAccount.balance), 0.0))
        .filter(BankAccount.user_id == user_id)
        .scalar()
        or 0.0
    )

    people = (
        db.query(LedgerPerson)
        .filter(LedgerPerson.user_id == user_id)
        .order_by(LedgerPerson.id.asc())
        .all()
    )
    people_summaries = []
    total_people_balance = 0.0
    for p in people:
        info = compute_person_balance(db, user_id, p)
        total_people_balance += info["balance"]
        people_summaries.append(
            {
                "id": info["id"],
                "name": info["name"],
                "opening_balance": info["opening_balance"],
                "opening_date": info["opening_date"],
                "total_credits": info["total_credits"],
                "total_debits": info["total_debits"],
                "balance": info["balance"],
                "overdraft_warning": info["overdraft_warning"],
            }
        )

    unassigned_txs = (
        db.query(Transaction)
        .filter(Transaction.user_id == user_id, Transaction.owner_type.is_(None))
        .all()
    )
    unassigned_count = len(unassigned_txs)
    unassigned_net = round(
        sum(
            float(t.amount)
            if (t.tx_type or "DEBIT").upper() == "CREDIT"
            else -float(t.amount)
            for t in unassigned_txs
        ),
        2,
    )

    user_own_money = round(bank_balance - total_people_balance, 2)
    tracked_total = round(user_own_money + total_people_balance, 2)
    difference = round(bank_balance - tracked_total, 2)
    # Also surface unassigned impact so user sees if untagged transactions need review
    reconciled = unassigned_count == 0 and abs(difference) < 0.01

    return {
        "bank_balance": round(bank_balance, 2),
        "total_people_balance": round(total_people_balance, 2),
        "user_own_money": user_own_money,
        "tracked_total": tracked_total,
        "difference": difference,
        "unassigned_count": unassigned_count,
        "unassigned_net": unassigned_net,
        "reconciled": reconciled,
        "people": people_summaries,
        "disclaimer": LEDGER_DISCLAIMER,
    }


def match_ledger_rule(
    db: Session,
    user_id: int,
    merchant: str,
    notes: str | None = None,
    raw_message: str | None = None,
) -> tuple[LedgerRule | None, bool]:
    """
    Match transaction text against user's ledger_rules.
    Returns (matched_rule, is_ambiguous).
    """
    rules = db.query(LedgerRule).filter(LedgerRule.user_id == user_id).all()
    if not rules:
        return (None, False)

    haystack = " ".join(filter(None, [merchant, notes, raw_message])).lower()
    matches: list[LedgerRule] = []
    for r in rules:
        val = (r.match_value or "").strip().lower()
        if not val:
            continue
        if val in haystack:
            matches.append(r)

    if len(matches) == 1:
        return (matches[0], False)
    if len(matches) > 1:
        # Multiple different people matched -> unsure
        person_ids = {m.ledger_person_id for m in matches}
        if len(person_ids) == 1:
            return (matches[0], False)
        return (None, True)
    return (None, False)


def apply_rule_to_existing_transactions(
    db: Session, user_id: int, rule: LedgerRule
) -> int:
    txs = db.query(Transaction).filter(Transaction.user_id == user_id).all()
    val = (rule.match_value or "").strip().lower()
    updated = 0
    if not val:
        return 0
    for t in txs:
        haystack = " ".join(filter(None, [t.merchant, t.notes])).lower()
        if val in haystack:
            t.owner_type = rule.owner_type
            t.ledger_person_id = rule.ledger_person_id
            t.split_percent = rule.split_percent
            updated += 1
    db.commit()
    return updated


def set_transaction_owner(
    db: Session,
    user_id: int,
    tx_id: int,
    owner_type: str,
    ledger_person_id: int | None = None,
    split_percent: float = 50.0,
) -> tuple[Transaction, str | None]:
    tx = (
        db.query(Transaction)
        .filter(Transaction.id == tx_id, Transaction.user_id == user_id)
        .first()
    )
    if not tx:
        raise ValueError("Transaction not found.")

    warning: str | None = None
    if owner_type in {"PERSON", "SHARED"}:
        if not ledger_person_id:
            raise ValueError(
                "ledger_person_id is required for PERSON or SHARED transactions."
            )
        person = (
            db.query(LedgerPerson)
            .filter(
                LedgerPerson.id == ledger_person_id, LedgerPerson.user_id == user_id
            )
            .first()
        )
        if not person:
            raise ValueError("Ledger person not found.")
        tx.owner_type = owner_type
        tx.ledger_person_id = ledger_person_id
        tx.split_percent = split_percent if owner_type == "SHARED" else 100.0
        db.commit()
        db.refresh(tx)
        info = compute_person_balance(db, user_id, person)
        warning = info["overdraft_warning"]
    else:
        tx.owner_type = "MINE"
        tx.ledger_person_id = None
        tx.split_percent = 50.0
        db.commit()
        db.refresh(tx)

    return tx, warning
