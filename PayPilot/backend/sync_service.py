from datetime import date, datetime
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from models import (
    AffordabilityGoal,
    AffordabilityReminder,
    BankAccount,
    Budget,
    IdempotencyRecord,
    LedgerPerson,
    LedgerRule,
    MerchantCategoryRule,
    Receipt,
    SmsTransactionQueue,
    SyncEvent,
    Transaction,
    User,
    UserCategory,
)
from realtime import event_bus

ENTITY_MODELS: dict[str, type] = {
    "profile": User,
    "transaction": Transaction,
    "category": UserCategory,
    "category_rule": MerchantCategoryRule,
    "budget": Budget,
    "goal": AffordabilityGoal,
    "reminder": AffordabilityReminder,
    "ledger_person": LedgerPerson,
    "ledger_rule": LedgerRule,
    "sms_queue": SmsTransactionQueue,
    "receipt": Receipt,
    "bank_account": BankAccount,
}


def _iso(val: Any) -> str | None:
    if val is None:
        return None
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    return str(val)


def parse_iso_dt(val: str | datetime | None) -> datetime | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.replace(tzinfo=None)
    s = str(val).strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    return dt.replace(tzinfo=None)


def serialize_entity(entity: str, row: Any) -> dict[str, Any]:
    """Serialize any synced ORM model into a JSON-safe dict."""
    base = {
        "id": row.id,
        "updated_at": _iso(getattr(row, "updated_at", None) or getattr(row, "created_at", None)),
        "deleted_at": _iso(getattr(row, "deleted_at", None)),
        "client_uuid": getattr(row, "client_uuid", None),
    }
    if entity == "profile":
        return {
            **base,
            "name": row.name,
            "email": row.email,
            "phone": row.phone,
            "monthly_income": row.monthly_income,
            "fixed_expenses": row.fixed_expenses,
            "emergency_fund": row.emergency_fund,
            "monthly_budget": row.monthly_budget,
            "savings_goal": row.savings_goal,
            "current_streak": row.current_streak,
        }
    if entity == "transaction":
        return {
            **base,
            "amount": row.amount,
            "category": row.category,
            "merchant": row.merchant,
            "payment_method": row.payment_method,
            "transaction_date": _iso(row.transaction_date),
            "notes": row.notes,
            "is_recurring": row.is_recurring,
            "receipt_id": row.receipt_id,
            "tx_type": row.tx_type,
            "reference_id": row.reference_id,
            "owner_type": row.owner_type,
            "ledger_person_id": row.ledger_person_id,
            "split_percent": row.split_percent,
            "created_at": _iso(row.created_at),
        }
    if entity == "category":
        return {**base, "name": row.name, "created_at": _iso(row.created_at)}
    if entity == "category_rule":
        return {
            **base,
            "merchant_name": row.merchant_name,
            "category": row.category,
            "is_custom": row.is_custom,
        }
    if entity == "budget":
        return {
            **base,
            "category": row.category,
            "limit_amount": row.limit_amount,
            "alerts_enabled": row.alerts_enabled,
            "month_year": row.month_year,
            "created_at": _iso(row.created_at),
        }
    if entity == "goal":
        return {
            **base,
            "item_name": row.item_name,
            "target_amount": row.target_amount,
            "saved_amount": row.saved_amount,
            "target_months": row.target_months,
            "status": row.status,
            "notes": row.notes,
            "created_at": _iso(row.created_at),
        }
    if entity == "reminder":
        return {
            **base,
            "item_name": row.item_name,
            "price": row.price,
            "remind_at": _iso(row.remind_at),
            "status": row.status,
            "created_at": _iso(row.created_at),
        }
    if entity == "ledger_person":
        return {
            **base,
            "name": row.name,
            "opening_balance": row.opening_balance,
            "opening_date": _iso(row.opening_date),
            "created_at": _iso(row.created_at),
        }
    if entity == "ledger_rule":
        return {
            **base,
            "ledger_person_id": row.ledger_person_id,
            "match_type": row.match_type,
            "match_value": row.match_value,
            "owner_type": row.owner_type,
            "split_percent": row.split_percent,
            "created_at": _iso(row.created_at),
        }
    if entity == "sms_queue":
        return {
            **base,
            "sender_id": row.sender_id,
            "raw_message": row.raw_message,
            "amount": row.amount,
            "tx_type": row.tx_type,
            "merchant": row.merchant,
            "category": row.category,
            "payment_method": row.payment_method,
            "reference_id": row.reference_id,
            "account_mask": row.account_mask,
            "status": row.status,
            "needs_confirmation": row.needs_confirmation,
            "transaction_date": _iso(row.transaction_date),
            "review_reason": row.review_reason,
            "extraction_source": row.extraction_source,
            "created_at": _iso(row.created_at),
        }
    if entity == "receipt":
        return {
            **base,
            "shop_name": row.shop_name,
            "total_amount": row.total_amount,
            "tax_amount": row.tax_amount,
            "bill_date": _iso(row.bill_date),
            "items": row.items,
            "image_reference": row.image_reference,
            "created_at": _iso(row.created_at),
        }
    if entity == "bank_account":
        return {
            **base,
            "bank_name": row.bank_name,
            "account_number_mask": row.account_number_mask,
            "account_type": row.account_type,
            "ifsc_code": row.ifsc_code,
            "upi_id": row.upi_id,
            "balance": row.balance,
            "last_synced": _iso(row.last_synced),
            "created_at": _iso(row.created_at),
        }
    return base


def record_sync_event(
    db: Session,
    user_id: int,
    entity: str,
    record_id: int,
    action: str,
    updated_at: datetime | None = None,
    *,
    commit: bool = True,
    publish: bool = True,
) -> SyncEvent:
    """Append a monotonic SyncEvent row and optionally notify live WebSocket clients."""
    ts = updated_at or datetime.utcnow()
    evt = SyncEvent(
        user_id=user_id,
        entity=entity,
        record_id=record_id,
        action=action,
        updated_at=ts,
    )
    db.add(evt)
    if commit:
        db.commit()
        db.refresh(evt)
    if publish:
        event_bus.publish_from_sync(user_id, entity, record_id, action, ts)
    return evt


def check_idempotency(
    db: Session,
    user_id: int,
    idempotency_key: str | None,
    client_uuid: str | None,
    model_cls: type,
) -> tuple[Any | None, dict[str, Any] | None]:
    """Return (existing_row, cached_response) if this request was already processed."""
    if idempotency_key:
        rec = (
            db.query(IdempotencyRecord)
            .filter(
                IdempotencyRecord.user_id == user_id,
                IdempotencyRecord.idempotency_key == idempotency_key,
            )
            .first()
        )
        if rec:
            row = db.query(model_cls).filter(model_cls.id == rec.record_id).first()
            return row, rec.response_json

    if client_uuid and hasattr(model_cls, "client_uuid"):
        q = db.query(model_cls).filter(model_cls.client_uuid == client_uuid)
        if hasattr(model_cls, "user_id"):
            q = q.filter(model_cls.user_id == user_id)
        if hasattr(model_cls, "deleted_at"):
            q = q.filter(model_cls.deleted_at.is_(None))
        row = q.first()
        if row:
            return row, None

    return None, None


def save_idempotency(
    db: Session,
    user_id: int,
    idempotency_key: str | None,
    entity: str,
    record_id: int,
    response_json: dict[str, Any] | None = None,
) -> None:
    if not idempotency_key:
        return
    exists = (
        db.query(IdempotencyRecord)
        .filter(
            IdempotencyRecord.user_id == user_id,
            IdempotencyRecord.idempotency_key == idempotency_key,
        )
        .first()
    )
    if exists:
        return
    db.add(
        IdempotencyRecord(
            user_id=user_id,
            idempotency_key=idempotency_key,
            entity=entity,
            record_id=record_id,
            response_json=response_json,
        )
    )
    db.commit()


def get_changes_since(
    db: Session,
    user_id: int,
    cursor: int | None,
    page: int = 1,
    page_size: int = 200,
) -> dict[str, Any]:
    """Return full paginated snapshot (cursor=None) or delta changes since cursor."""
    latest_seq = (
        db.query(func.max(SyncEvent.id))
        .filter(SyncEvent.user_id == user_id)
        .scalar()
        or 0
    )

    if cursor is None:
        all_items: list[dict[str, Any]] = []
        for entity, model_cls in ENTITY_MODELS.items():
            if entity == "profile":
                q = db.query(model_cls).filter(model_cls.id == user_id)
            else:
                q = db.query(model_cls).filter(model_cls.user_id == user_id)
            if hasattr(model_cls, "deleted_at"):
                q = q.filter(model_cls.deleted_at.is_(None))
            for row in q.order_by(model_cls.id.asc()).all():
                all_items.append(
                    {
                        "entity": entity,
                        "id": row.id,
                        "action": "upsert",
                        "record": serialize_entity(entity, row),
                    }
                )
        start = max(0, (page - 1) * page_size)
        end = start + page_size
        slice_items = all_items[start:end]
        return {
            "cursor": latest_seq,
            "page": page,
            "page_size": page_size,
            "has_more": end < len(all_items),
            "total": len(all_items),
            "changes": slice_items,
        }

    events = (
        db.query(SyncEvent)
        .filter(SyncEvent.user_id == user_id, SyncEvent.id > cursor)
        .order_by(SyncEvent.id.asc())
        .limit(page_size)
        .all()
    )
    if not events:
        return {
            "cursor": cursor,
            "page": 1,
            "page_size": page_size,
            "has_more": False,
            "changes": [],
        }

    new_cursor = events[-1].id
    has_more = (
        db.query(SyncEvent.id)
        .filter(SyncEvent.user_id == user_id, SyncEvent.id > new_cursor)
        .first()
        is not None
    )

    # Collapse multiple events for the same (entity, record_id) to its latest action
    latest_by_key: dict[tuple[str, int], SyncEvent] = {}
    for evt in events:
        latest_by_key[(evt.entity, evt.record_id)] = evt

    changes: list[dict[str, Any]] = []
    for (entity, rec_id), evt in latest_by_key.items():
        model_cls = ENTITY_MODELS.get(entity)
        if not model_cls:
            continue
        if entity == "profile":
            row = (
                db.query(model_cls)
                .execution_options(include_deleted=True)
                .filter(model_cls.id == rec_id)
                .first()
            )
        else:
            row = (
                db.query(model_cls)
                .execution_options(include_deleted=True)
                .filter(model_cls.id == rec_id, model_cls.user_id == user_id)
                .first()
            )
        if not row:
            changes.append(
                {
                    "entity": entity,
                    "id": rec_id,
                    "action": "delete",
                    "record": {"id": rec_id, "deleted_at": _iso(evt.updated_at)},
                }
            )
        else:
            is_deleted = getattr(row, "deleted_at", None) is not None
            changes.append(
                {
                    "entity": entity,
                    "id": rec_id,
                    "action": "delete" if is_deleted else evt.action,
                    "record": serialize_entity(entity, row),
                }
            )

    return {
        "cursor": new_cursor,
        "page": 1,
        "page_size": page_size,
        "has_more": has_more,
        "changes": changes,
    }
