import csv
import io
import os
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta

from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    Request,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import (
    Flowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy.orm import Session

from ai_analytics import (
    EXPENSE_FILTER,
    compute_dashboard,
    compute_prediction,
    compute_savings_tips,
    format_inr,
    get_profile_completeness,
    handle_chat,
)
from auth import (
    create_access_token,
    decode_token,
    get_current_user,
    hash_password,
    rate_limit,
    verify_password,
)
from config import get_settings
from database import get_db, init_db
from realtime import event_bus
from sync_service import (
    check_idempotency,
    get_changes_since,
    parse_iso_dt,
    record_sync_event,
    save_idempotency,
    serialize_entity,
)
from models import (
    AffordabilityGoal,
    AffordabilityReminder,
    BankAccount,
    Budget,
    ChatHistory,
    LedgerPerson,
    LedgerRule,
    MerchantCategoryRule,
    Receipt,
    RiskSnapshot,
    SafetyAlert,
    SmsTransactionQueue,
    Transaction,
    User,
)
from modules.affordability import (
    create_affordability_goal,
    create_affordability_reminder,
    evaluate_affordability,
)
from modules.auto_categorizer import (
    categorize_merchant,
    categorize_with_source,
    create_custom_category,
    get_allowed_categories,
    save_merchant_rule,
)
from modules.friend_ledger import (
    apply_rule_to_existing_transactions,
    compute_ledger_summary,
    compute_person_balance,
    effective_user_expense,
    match_ledger_rule,
    set_transaction_owner,
)
from modules.receipt_scanner import (
    extract_text_from_image,
    parse_receipt_text,
    save_approved_receipt,
    scan_receipt_images,
)
from ml.predictor import get_model_info
from modules.sms_reader import (
    PRIVACY_POLICY_TEXT,
    confirm_sms_item,
    parse_sms_message,
    process_and_store_sms,
    reject_sms_item,
)
from modules.safety_center import (
    compute_emergency_plan,
    compute_need_cash_now,
    compute_risk_score,
    compute_runway_and_fund,
    contribute_to_pot,
    evaluate_and_create_alerts,
    get_or_create_safety_settings,
    toggle_emergency_mode,
    update_safety_settings,
    withdraw_from_pot,
)
from modules.safety_config import SAFETY_DISCLAIMER
from modules.safety_forecast import compute_monthly_forecast
from schemas import (
    AffordabilityCheckIn,
    AffordabilityGoalCreate,
    AffordabilityReminderCreate,
    AutoCategorizeIn,
    BankAccountCreate,
    BudgetCreate,
    CategoryCreate,
    CategoryRuleCreate,
    ChatRequest,
    EmergencyModeToggle,
    FinanceProfileUpdate,
    LedgerBulkTagIn,
    LedgerPersonCreate,
    LedgerPersonUpdate,
    LedgerRuleCreate,
    NeedCashIn,
    PotContributeIn,
    PotWithdrawIn,
    ReceiptParseIn,
    ReceiptSaveIn,
    SafetySettingsUpdate,
    SmsBatchIn,
    SmsConfirmIn,
    SmsMessageIn,
    TokenResponse,
    TransactionCreate,
    TransactionOwnerUpdate,
    TransactionUpdate,
    UserLogin,
    UserRegister,
)

FRONTEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    await event_bus.start()
    try:
        yield
    finally:
        await event_bus.stop()


app = FastAPI(title="PayPilot API", version="1.0.0", lifespan=lifespan)

_allowed_origins = [
    o.strip() for o in get_settings().ALLOWED_ORIGINS.split(",") if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
    )
    return response


def _tx_to_dict(t: Transaction) -> dict:
    return {
        "id": t.id,
        "user_id": t.user_id,
        "amount": t.amount,
        "category": t.category,
        "merchant": t.merchant,
        "payment_method": t.payment_method,
        "transaction_date": t.transaction_date.isoformat(),
        "notes": t.notes,
        "is_recurring": t.is_recurring,
        "receipt_id": t.receipt_id,
        "tx_type": t.tx_type or "DEBIT",
        "reference_id": t.reference_id,
        "owner_type": t.owner_type,
        "ledger_person_id": t.ledger_person_id,
        "split_percent": t.split_percent,
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "updated_at": (t.updated_at or t.created_at).isoformat() if (t.updated_at or t.created_at) else None,
        "deleted_at": t.deleted_at.isoformat() if t.deleted_at else None,
        "client_uuid": t.client_uuid,
    }


def _serve_frontend(filename: str) -> FileResponse:
    path = os.path.join(FRONTEND_DIR, filename)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail=f"{filename} not found")
    return FileResponse(path)


# --- Static Web Frontend & PWA ---
@app.get("/", include_in_schema=False)
def serve_index():
    return _serve_frontend("index.html")


@app.get("/index.html", include_in_schema=False)
def serve_index_html():
    return _serve_frontend("index.html")


@app.get("/login.html", include_in_schema=False)
def serve_login_html():
    return _serve_frontend("login.html")


@app.get("/statement.html", include_in_schema=False)
def serve_statement_html():
    return _serve_frontend("statement.html")


@app.get("/manifest.json", include_in_schema=False)
def serve_manifest():
    return _serve_frontend("manifest.json")


@app.get("/service-worker.js", include_in_schema=False)
def serve_sw():
    return FileResponse(
        os.path.join(FRONTEND_DIR, "service-worker.js"),
        media_type="application/javascript",
    )


@app.get("/static_demo_api.js", include_in_schema=False)
def serve_static_demo_api():
    return FileResponse(
        os.path.join(FRONTEND_DIR, "static_demo_api.js"),
        media_type="application/javascript",
    )


@app.get("/icon.svg", include_in_schema=False)
def serve_icon():
    return FileResponse(
        os.path.join(FRONTEND_DIR, "icon.svg"),
        media_type="image/svg+xml",
    )


@app.get("/icon-192.png", include_in_schema=False)
def serve_icon_192():
    return FileResponse(
        os.path.join(FRONTEND_DIR, "icon-192.png"),
        media_type="image/png",
    )


@app.get("/icon-512.png", include_in_schema=False)
def serve_icon_512():
    return FileResponse(
        os.path.join(FRONTEND_DIR, "icon-512.png"),
        media_type="image/png",
    )


@app.get("/apple-touch-icon.png", include_in_schema=False)
def serve_apple_touch_icon():
    return FileResponse(
        os.path.join(FRONTEND_DIR, "apple-touch-icon.png"),
        media_type="image/png",
    )


@app.get("/download/paypilot.apk", include_in_schema=False)
def serve_apk_download():
    apk_path = os.path.join(
        FRONTEND_DIR,
        "frontend",
        "build",
        "app",
        "outputs",
        "apk",
        "release",
        "app-release.apk",
    )
    if not os.path.exists(apk_path):
        raise HTTPException(status_code=404, detail="APK not built yet")
    return FileResponse(
        apk_path,
        media_type="application/vnd.android.package-archive",
        filename="PayPilot.apk",
    )


@app.get("/health")
def health_check():
    return {"status": "ok", "app": "PayPilot"}


# --- Auth ---
@app.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("register", 15, 60))],
)
def register(payload: UserRegister, db: Session = Depends(get_db)):
    existing = (
        db.query(User).filter(User.email == payload.email.lower().strip()).first()
    )
    if existing:
        raise HTTPException(status_code=400, detail="Email is already registered.")

    user = User(
        name=payload.name.strip(),
        email=payload.email.lower().strip(),
        phone=payload.phone.strip(),
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token({"user_id": user.id, "email": user.email})
    return TokenResponse(
        access_token=token,
        user_id=user.id,
        name=user.name,
        email=user.email,
    )


@app.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(rate_limit("login", 30, 60))],
)
def login(payload: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    token = create_access_token({"user_id": user.id, "email": user.email})
    return TokenResponse(
        access_token=token,
        user_id=user.id,
        name=user.name,
        email=user.email,
    )


# --- Financial Profile ---
@app.get("/api/profile/finance")
def get_finance_profile(current_user: User = Depends(get_current_user)):
    incomplete, missing = get_profile_completeness(current_user)
    return {
        "id": current_user.id,
        "name": current_user.name,
        "email": current_user.email,
        "phone": current_user.phone,
        "monthly_income": current_user.monthly_income,
        "fixed_expenses": current_user.fixed_expenses,
        "emergency_fund": current_user.emergency_fund,
        "monthly_budget": current_user.monthly_budget,
        "savings_goal": current_user.savings_goal,
        "current_streak": current_user.current_streak,
        "profile_incomplete": incomplete,
        "missing_fields": missing,
    }


@app.put("/api/profile/finance")
def update_finance_profile(
    payload: FinanceProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    for field in [
        "monthly_income",
        "fixed_expenses",
        "emergency_fund",
        "monthly_budget",
        "savings_goal",
    ]:
        val = getattr(payload, field)
        if val is not None:
            setattr(current_user, field, val)
    current_user.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(current_user)
    record_sync_event(db, current_user.id, "profile", current_user.id, "upsert", current_user.updated_at)
    return get_finance_profile(current_user)


# --- Dashboard, Prediction, Savings Tips ---
@app.get("/dashboard")
def get_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return compute_dashboard(db, current_user)


@app.get("/prediction")
def get_prediction(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return compute_prediction(db, current_user)


@app.get("/savings-tips")
def get_savings_tips(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return compute_savings_tips(db, current_user)


# --- Transactions ---
@app.get("/transactions")
def list_transactions(
    category: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    merchant: str | None = None,
    tx_type: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Transaction).filter(Transaction.user_id == current_user.id)
    if category:
        q = q.filter(Transaction.category == category)
    if start_date:
        q = q.filter(Transaction.transaction_date >= start_date)
    if end_date:
        q = q.filter(Transaction.transaction_date <= end_date)
    if merchant:
        q = q.filter(Transaction.merchant.ilike(f"%{merchant.strip()}%"))
    if tx_type:
        q = q.filter(Transaction.tx_type == tx_type.upper())

    rows = q.order_by(Transaction.transaction_date.desc(), Transaction.id.desc()).all()
    return [_tx_to_dict(t) for t in rows]


@app.post("/transactions", status_code=status.HTTP_201_CREATED)
def create_transaction(
    payload: TransactionCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    existing_row, cached_resp = check_idempotency(
        db, current_user.id, idempotency_key, payload.client_uuid, Transaction
    )
    if cached_resp is not None:
        return cached_resp
    if existing_row is not None:
        return _tx_to_dict(existing_row)

    cat = payload.category
    if not cat:
        cat = categorize_merchant(
            db,
            current_user.id,
            payload.merchant,
            amount=payload.amount,
            tx_type=payload.tx_type,
        )
    owner_type: str | None = payload.owner_type
    ledger_person_id = payload.ledger_person_id
    split_percent = payload.split_percent
    if ledger_person_id is not None:
        owned_person = (
            db.query(LedgerPerson)
            .filter(
                LedgerPerson.id == ledger_person_id,
                LedgerPerson.user_id == current_user.id,
            )
            .first()
        )
        if not owned_person:
            raise HTTPException(status_code=404, detail="Ledger person not found.")
    if owner_type is None or (owner_type == "MINE" and ledger_person_id is None):
        matched_rule, ambiguous = match_ledger_rule(
            db, current_user.id, payload.merchant, notes=payload.notes
        )
        if matched_rule and not ambiguous:
            owner_type = matched_rule.owner_type
            ledger_person_id = matched_rule.ledger_person_id
            split_percent = matched_rule.split_percent

    now = datetime.utcnow()
    tx = Transaction(
        user_id=current_user.id,
        amount=payload.amount,
        category=cat,
        merchant=payload.merchant.strip(),
        payment_method=payload.payment_method,
        transaction_date=payload.transaction_date or date.today(),
        notes=payload.notes,
        is_recurring=payload.is_recurring,
        tx_type=payload.tx_type,
        reference_id=payload.reference_id,
        owner_type=owner_type,
        ledger_person_id=ledger_person_id,
        split_percent=split_percent,
        client_uuid=payload.client_uuid,
        updated_at=now,
    )
    db.add(tx)
    db.commit()
    db.refresh(tx)
    res_dict = _tx_to_dict(tx)
    save_idempotency(db, current_user.id, idempotency_key, "transaction", tx.id, res_dict)
    record_sync_event(db, current_user.id, "transaction", tx.id, "upsert", tx.updated_at)
    return res_dict


def _update_tx_impl(
    tx_id: int,
    payload: TransactionUpdate,
    current_user: User,
    db: Session,
) -> dict:
    tx = (
        db.query(Transaction)
        .filter(Transaction.id == tx_id, Transaction.user_id == current_user.id)
        .first()
    )
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found.")

    old_category = tx.category
    server_ts = tx.updated_at or tx.created_at or datetime.utcnow()
    base_ts = parse_iso_dt(payload.base_updated_at)
    client_ts = parse_iso_dt(payload.client_updated_at) or datetime.utcnow()
    conflict_info = None

    if base_ts is not None and server_ts > base_ts:
        # Both devices edited while one was offline; last-write-wins by timestamp
        if client_ts >= server_ts:
            conflict_info = {
                "entity": "transaction",
                "id": tx.id,
                "resolution": "client_wins_last_write",
                "server_updated_at": server_ts.isoformat(),
                "client_updated_at": client_ts.isoformat(),
                "superseded_record": _tx_to_dict(tx),
            }
        else:
            conflict_info = {
                "entity": "transaction",
                "id": tx.id,
                "resolution": "server_wins_last_write",
                "server_updated_at": server_ts.isoformat(),
                "client_updated_at": client_ts.isoformat(),
                "server_record": _tx_to_dict(tx),
            }
            out = _tx_to_dict(tx)
            out["conflict"] = conflict_info
            return out

    for field in [
        "amount",
        "category",
        "merchant",
        "payment_method",
        "transaction_date",
        "notes",
        "is_recurring",
        "tx_type",
        "reference_id",
    ]:
        val = getattr(payload, field)
        if val is not None:
            setattr(tx, field, val)

    tx.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(tx)

    # Save learned rule for FUTURE payments when category is edited (leave past rows alone unless requested)
    if (
        payload.category
        and payload.category != old_category
        and (tx.tx_type or "DEBIT") != "CREDIT"
    ):
        save_merchant_rule(
            db,
            current_user.id,
            tx.merchant,
            payload.category,
            apply_to_existing=payload.apply_category_to_past,
        )

    record_sync_event(db, current_user.id, "transaction", tx.id, "upsert", tx.updated_at)
    out = _tx_to_dict(tx)
    if conflict_info:
        out["conflict"] = conflict_info
    return out


@app.put("/transactions/{tx_id}")
def update_transaction_put(
    tx_id: int,
    payload: TransactionUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _update_tx_impl(tx_id, payload, current_user, db)


@app.patch("/transactions/{tx_id}")
def update_transaction_patch(
    tx_id: int,
    payload: TransactionUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _update_tx_impl(tx_id, payload, current_user, db)


@app.delete("/transactions/{tx_id}")
def delete_transaction(
    tx_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tx = (
        db.query(Transaction)
        .filter(Transaction.id == tx_id, Transaction.user_id == current_user.id)
        .first()
    )
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    now = datetime.utcnow()
    tx.deleted_at = now
    tx.updated_at = now
    db.commit()
    record_sync_event(db, current_user.id, "transaction", tx_id, "delete", now)
    return {"deleted": True, "id": tx_id}


# --- AI Chat ---
@app.post("/chat", dependencies=[Depends(rate_limit("chat", 40, 60))])
def chat_endpoint(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    reply, added_tx = handle_chat(db, current_user, payload.message)
    return {
        "reply": reply,
        "added_transaction": _tx_to_dict(added_tx) if added_tx else None,
    }


@app.get("/chat/history")
def chat_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(ChatHistory)
        .filter(ChatHistory.user_id == current_user.id)
        .order_by(ChatHistory.id.asc())
        .limit(100)
        .all()
    )
    return [
        {
            "id": r.id,
            "role": r.role,
            "message": r.message,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


# --- Statements & Export (CSV / PDF with chart) ---
def _query_statement_rows(
    db: Session,
    user_id: int,
    month: int | None,
    year: int | None,
    category: str | None,
    payment_method: str | None,
) -> list[Transaction]:
    q = db.query(Transaction).filter(Transaction.user_id == user_id)
    if category:
        q = q.filter(Transaction.category == category)
    if payment_method:
        q = q.filter(Transaction.payment_method == payment_method)
    rows = q.order_by(Transaction.transaction_date.desc(), Transaction.id.desc()).all()

    filtered: list[Transaction] = []
    for t in rows:
        if year is not None and t.transaction_date.year != year:
            continue
        if month is not None and t.transaction_date.month != month:
            continue
        filtered.append(t)
    return filtered


@app.get("/statements/summary")
def statements_summary(
    month: int | None = Query(None, ge=1, le=12),
    year: int | None = Query(None, ge=2000, le=2100),
    category: str | None = None,
    payment_method: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = _query_statement_rows(
        db, current_user.id, month, year, category, payment_method
    )

    # Spending excludes CREDIT and friend-owned (PERSON) / friend-split portion
    debits = [t for t in rows if effective_user_expense(t) > 0]
    total_spending = round(sum(effective_user_expense(t) for t in rows), 2)
    total_credits = round(
        sum(t.amount for t in rows if (t.tx_type or "DEBIT").upper() == "CREDIT"), 2
    )

    merchant_totals: dict[str, float] = defaultdict(float)
    cat_totals: dict[str, float] = defaultdict(float)
    for t in debits:
        eff = effective_user_expense(t)
        merchant_totals[t.merchant] += eff
        cat_totals[t.category] += eff

    top_merchant = (
        max(merchant_totals.items(), key=lambda x: x[1])[0] if merchant_totals else None
    )
    category_breakdown = [
        {"category": k, "amount": round(v, 2)}
        for k, v in sorted(cat_totals.items(), key=lambda x: x[1], reverse=True)
    ]

    return {
        "total_spending": total_spending,
        "total_credits": total_credits,
        "transaction_count": len(rows),
        "expense_count": len(debits),
        "top_merchant": top_merchant,
        "category_breakdown": category_breakdown,
        "transactions": [_tx_to_dict(t) for t in rows],
    }


@app.get("/statements/export")
def export_statement(
    format: str = Query("csv", pattern="^(csv|pdf)$"),
    month: int | None = Query(None, ge=1, le=12),
    year: int | None = Query(None, ge=2000, le=2100),
    category: str | None = None,
    payment_method: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = _query_statement_rows(
        db, current_user.id, month, year, category, payment_method
    )
    debits = [t for t in rows if effective_user_expense(t) > 0]
    total_spending = sum(effective_user_expense(t) for t in rows)

    if format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "Date",
                "Merchant",
                "Category",
                "Payment Method",
                "Type",
                "Owner",
                "Amount (INR)",
                "Reference ID",
            ]
        )
        for t in rows:
            writer.writerow(
                [
                    t.transaction_date.isoformat(),
                    t.merchant,
                    t.category,
                    t.payment_method,
                    t.tx_type or "DEBIT",
                    t.owner_type or "Unassigned",
                    f"{t.amount:.2f}",
                    t.reference_id or "",
                ]
            )
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={
                "Content-Disposition": "attachment; filename=paypilot_statement.csv"
            },
        )

    # PDF export with category bar chart
    pdf_buf = io.BytesIO()
    doc = SimpleDocTemplate(pdf_buf, pagesize=A4)
    styles = getSampleStyleSheet()
    # pyrefly: ignore[bad-assignment]
    story: list[Flowable] = [
        Paragraph("PayPilot Financial Statement", styles["Title"]),
        Paragraph(
            f"Account Holder: {current_user.name} | Total Spending (excl. Credits): {format_inr(total_spending)}",
            styles["Normal"],
        ),
        Spacer(1, 12),
    ]

    cat_totals: dict[str, float] = defaultdict(float)
    for t in debits:
        cat_totals[t.category] += effective_user_expense(t)

    if cat_totals:
        drawing = Drawing(440, 160)
        chart = VerticalBarChart()
        chart.x = 40
        chart.y = 30
        chart.height = 110
        chart.width = 360
        cats = list(cat_totals.keys())[:6]
        chart.data = [tuple(round(cat_totals[c], 2) for c in cats)]  # type: ignore[assignment]
        chart.categoryAxis.categoryNames = cats
        chart.bars[0].fillColor = colors.HexColor("#6C63FF")
        drawing.add(chart)
        story.append(drawing)
        story.append(Spacer(1, 12))

    table_data = [["Date", "Merchant", "Category", "Method", "Type", "Owner", "Amount"]]
    for t in rows[:60]:
        table_data.append(
            [
                t.transaction_date.isoformat(),
                (t.merchant or "")[:22],
                t.category,
                t.payment_method,
                t.tx_type or "DEBIT",
                t.owner_type or "Unassigned",
                format_inr(t.amount, decimals=2),
            ]
        )
    tbl = Table(table_data, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#6C63FF")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
            ]
        )
    )
    # pyrefly: ignore[bad-argument-type]
    story.append(tbl)
    # pyrefly: ignore[bad-argument-type]
    doc.build(stotyuiry)
    return Response(
        content=pdf_buf.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=paypilot_statement.pdf"},
    )


# --- Bank Accounts ---
@app.get("/bank-accounts")
def list_bank_accounts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.query(BankAccount).filter(BankAccount.user_id == current_user.id).all()
    return [
        {
            "id": b.id,
            "bank_name": b.bank_name,
            "account_number_mask": b.account_number_mask,
            "account_type": b.account_type,
            "ifsc_code": b.ifsc_code,
            "upi_id": b.upi_id,
            "balance": b.balance,
            "last_synced": b.last_synced.isoformat() if b.last_synced else None,
        }
        for b in rows
    ]


@app.post("/bank-accounts", status_code=status.HTTP_201_CREATED)
def add_bank_account(
    payload: BankAccountCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    acc = BankAccount(
        user_id=current_user.id,
        bank_name=payload.bank_name,
        account_number_mask=payload.account_number_mask,
        account_type=payload.account_type,
        ifsc_code=payload.ifsc_code,
        upi_id=payload.upi_id,
        balance=payload.balance,
    )
    db.add(acc)
    db.commit()
    db.refresh(acc)
    record_sync_event(db, current_user.id, "bank_account", acc.id, "upsert", acc.updated_at)
    return {
        "id": acc.id,
        "bank_name": acc.bank_name,
        "account_number_mask": acc.account_number_mask,
        "account_type": acc.account_type,
        "balance": acc.balance,
    }


@app.post("/bank-accounts/{account_id}/sync")
def sync_bank_account(
    account_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    acc = (
        db.query(BankAccount)
        .filter(BankAccount.id == account_id, BankAccount.user_id == current_user.id)
        .first()
    )
    if not acc:
        raise HTTPException(status_code=404, detail="Bank account not found.")

    today = date.today()
    sample_feed = [
        {
            "merchant": "Swiggy",
            "amount": 349.0,
            "tx_type": "DEBIT",
            "reference_id": f"BNK-{acc.id}-{today.strftime('%Y%m')}-01",
        },
        {
            "merchant": "Airtel",
            "amount": 799.0,
            "tx_type": "DEBIT",
            "reference_id": f"BNK-{acc.id}-{today.strftime('%Y%m')}-02",
        },
    ]

    imported = 0
    skipped = 0
    for item in sample_feed:
        exists = (
            db.query(Transaction.id)
            .filter(
                Transaction.user_id == current_user.id,
                Transaction.reference_id == item["reference_id"],
            )
            .first()
        )
        if exists:
            skipped += 1
            continue
        cat = categorize_merchant(
            db,
            current_user.id,
            str(item["merchant"]),
            float(str(item["amount"])),
            str(item["tx_type"]),
        )
        db.add(
            Transaction(
                user_id=current_user.id,
                amount=item["amount"],
                category=cat,
                merchant=item["merchant"],
                payment_method="Bank Sync",
                transaction_date=today,
                notes=f"Synced from {acc.bank_name} ({acc.account_number_mask})",
                tx_type=item["tx_type"],
                reference_id=item["reference_id"],
            )
        )
        imported += 1

    acc.last_synced = datetime.now(UTC).replace(tzinfo=None)
    db.commit()
    return {"synced": True, "imported": imported, "duplicates_skipped": skipped}


# --- Budgets (50/80/100% Alerts) ---
@app.get("/budgets")
def list_budgets(
    month_year: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_my = month_year or date.today().strftime("%Y-%m")
    rows = (
        db.query(Budget)
        .filter(Budget.user_id == current_user.id, Budget.month_year == target_my)
        .all()
    )
    year, mon = map(int, target_my.split("-"))
    start_d = date(year, mon, 1)
    if mon == 12:
        end_d = date(year + 1, 1, 1)
    else:
        end_d = date(year, mon + 1, 1)

    result = []
    for b in rows:
        cat_txs = (
            db.query(Transaction)
            .filter(
                Transaction.user_id == current_user.id,
                EXPENSE_FILTER,
                Transaction.category == b.category,
                Transaction.transaction_date >= start_d,
                Transaction.transaction_date < end_d,
            )
            .all()
        )
        spent = sum(effective_user_expense(t) for t in cat_txs)
        pct = round((spent / b.limit_amount) * 100, 1) if b.limit_amount > 0 else 0.0
        alert = None
        if b.alerts_enabled:
            if pct >= 100:
                alert = "100% exceeded"
            elif pct >= 80:
                alert = "80% warning"
            elif pct >= 50:
                alert = "50% reached"

        result.append(
            {
                "id": b.id,
                "category": b.category,
                "limit_amount": b.limit_amount,
                "spent_amount": round(float(spent), 2),
                "percent_used": pct,
                "alert_level": alert,
                "alerts_enabled": b.alerts_enabled,
                "month_year": b.month_year,
            }
        )
    return result


@app.post("/budgets", status_code=status.HTTP_201_CREATED)
def upsert_budget(
    payload: BudgetCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    my = payload.month_year or date.today().strftime("%Y-%m")
    existing = (
        db.query(Budget)
        .filter(
            Budget.user_id == current_user.id,
            Budget.category == payload.category,
            Budget.month_year == my,
        )
        .first()
    )
    if existing:
        existing.limit_amount = payload.limit_amount
        existing.alerts_enabled = payload.alerts_enabled
        existing.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(existing)
        record_sync_event(db, current_user.id, "budget", existing.id, "upsert", existing.updated_at)
        return {
            "id": existing.id,
            "category": existing.category,
            "limit_amount": existing.limit_amount,
            "month_year": my,
        }

    b = Budget(
        user_id=current_user.id,
        category=payload.category,
        limit_amount=payload.limit_amount,
        alerts_enabled=payload.alerts_enabled,
        month_year=my,
        client_uuid=payload.client_uuid,
        updated_at=datetime.utcnow(),
    )
    db.add(b)
    db.commit()
    db.refresh(b)
    record_sync_event(db, current_user.id, "budget", b.id, "upsert", b.updated_at)
    return {
        "id": b.id,
        "category": b.category,
        "limit_amount": b.limit_amount,
        "month_year": my,
    }


@app.delete("/budgets/{budget_id}")
def delete_budget(
    budget_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    b = (
        db.query(Budget)
        .filter(Budget.id == budget_id, Budget.user_id == current_user.id)
        .first()
    )
    if not b:
        raise HTTPException(status_code=404, detail="Budget not found.")
    now = datetime.utcnow()
    b.deleted_at = now
    b.updated_at = now
    db.commit()
    record_sync_event(db, current_user.id, "budget", budget_id, "delete", now)
    return {"deleted": True}


# --- Module 1: SMS Reader ---
@app.get("/api/sms/privacy-policy")
def sms_privacy_policy():
    return {
        "title": "SMS Permission & Privacy",
        "policy_text": PRIVACY_POLICY_TEXT,
        "android_only": True,
        "ios_note": "iOS does not permit third-party apps to read SMS. Please use manual entry or bank linking on iOS.",
    }


@app.get("/api/sms/model-info")
def sms_model_info():
    return get_model_info()


@app.post("/api/sms/parse")
def sms_parse_preview(
    payload: SmsMessageIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    parsed = parse_sms_message(payload.sender_id, payload.message, payload.received_at)
    if parsed.get("accepted"):
        cat, src, cat_conf = categorize_with_source(
            db, current_user.id, parsed["merchant"], parsed["amount"], parsed["tx_type"]
        )
        parsed["category"] = cat
        parsed["category_source"] = src
        parsed["category_confidence"] = cat_conf
        if parsed.get("transaction_date"):
            parsed["transaction_date"] = parsed["transaction_date"].isoformat()
    return parsed


@app.post("/api/sms/process")
def sms_process(
    payload: SmsMessageIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    res = process_and_store_sms(
        db, current_user.id, payload.sender_id, payload.message, payload.received_at
    )
    if res.get("status") == "saved" and res.get("transaction_id"):
        record_sync_event(db, current_user.id, "transaction", res["transaction_id"], "upsert")
    elif res.get("status") == "pending_review" and res.get("queue_id"):
        record_sync_event(db, current_user.id, "sms_queue", res["queue_id"], "upsert")
    return res


@app.post("/api/sms/sync-batch")
def sms_sync_batch(
    payload: SmsBatchIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    results = []
    summary = {"saved": 0, "pending_review": 0, "skipped": 0, "duplicate_skipped": 0}
    for msg in payload.messages:
        res = process_and_store_sms(
            db, current_user.id, msg.sender_id, msg.message, msg.received_at
        )
        summary[res["status"]] = summary.get(res["status"], 0) + 1
        results.append(res)
        if res.get("status") == "saved" and res.get("transaction_id"):
            record_sync_event(db, current_user.id, "transaction", res["transaction_id"], "upsert")
        elif res.get("status") == "pending_review" and res.get("queue_id"):
            record_sync_event(db, current_user.id, "sms_queue", res["queue_id"], "upsert")
    return {"summary": summary, "results": results}


@app.get("/api/sms/pending")
def sms_pending(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(SmsTransactionQueue)
        .filter(
            SmsTransactionQueue.user_id == current_user.id,
            SmsTransactionQueue.status == "PENDING",
        )
        .order_by(SmsTransactionQueue.id.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "sender_id": r.sender_id,
            "raw_message": r.raw_message,
            "amount": r.amount,
            "tx_type": r.tx_type,
            "merchant": r.merchant,
            "category": r.category,
            "payment_method": r.payment_method,
            "reference_id": r.reference_id,
            "account_mask": r.account_mask,
            "status": r.status,
            "extraction_source": r.extraction_source,
            "transaction_date": r.transaction_date.isoformat()
            if r.transaction_date
            else None,
            "review_reason": r.review_reason,
        }
        for r in rows
    ]


@app.post("/api/sms/confirm/{queue_id}")
def sms_confirm(
    queue_id: int,
    payload: SmsConfirmIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        tx = confirm_sms_item(
            db,
            current_user.id,
            queue_id,
            merchant=payload.merchant,
            amount=payload.amount,
            category=payload.category,
            tx_type=payload.tx_type,
            payment_method=payload.payment_method,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    record_sync_event(db, current_user.id, "sms_queue", queue_id, "upsert")
    record_sync_event(db, current_user.id, "transaction", tx.id, "upsert", tx.updated_at)
    return {"confirmed": True, "transaction": _tx_to_dict(tx)}


@app.post("/api/sms/reject/{queue_id}")
def sms_reject(
    queue_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        item = reject_sms_item(db, current_user.id, queue_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    record_sync_event(db, current_user.id, "sms_queue", item.id, "upsert")
    return {"rejected": True, "id": item.id, "status": item.status}


# --- Module 2: Categories & Auto-Categorizer ---
@app.get("/api/categories")
def list_categories(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return {"categories": get_allowed_categories(db, current_user.id)}


@app.post("/api/categories", status_code=status.HTTP_201_CREATED)
def add_category(
    payload: CategoryCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        cat = create_custom_category(db, current_user.id, payload.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    record_sync_event(db, current_user.id, "category", cat.id, "upsert")
    return {"id": cat.id, "name": cat.name}


@app.post("/api/categories/auto-categorize")
def auto_categorize_endpoint(
    payload: AutoCategorizeIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cat, source, conf = categorize_with_source(
        db, current_user.id, payload.merchant, amount=payload.amount
    )
    return {"category": cat, "source": source, "confidence": conf}


@app.get("/api/categories/rules")
def list_category_rules(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(MerchantCategoryRule)
        .filter(MerchantCategoryRule.user_id == current_user.id)
        .order_by(MerchantCategoryRule.updated_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "merchant_name": r.merchant_name,
            "category": r.category,
            "is_custom": r.is_custom,
        }
        for r in rows
    ]


@app.post("/api/categories/rules", status_code=status.HTTP_201_CREATED)
def create_category_rule(
    payload: CategoryRuleCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        rule = save_merchant_rule(
            db,
            current_user.id,
            payload.merchant_name,
            payload.category,
            apply_to_existing=payload.apply_to_existing,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    record_sync_event(db, current_user.id, "category_rule", rule.id, "upsert", rule.updated_at)
    return {
        "id": rule.id,
        "merchant_name": rule.merchant_name,
        "category": rule.category,
    }


# --- Module 3: Affordability ---
@app.post(
    "/api/affordability/check",
    dependencies=[Depends(rate_limit("affordability", 40, 60))],
)
def affordability_check(
    payload: AffordabilityCheckIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return evaluate_affordability(db, current_user, payload.query)


@app.get("/api/affordability/goals")
def list_affordability_goals(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(AffordabilityGoal)
        .filter(AffordabilityGoal.user_id == current_user.id)
        .order_by(AffordabilityGoal.id.desc())
        .all()
    )
    return [
        {
            "id": g.id,
            "item_name": g.item_name,
            "target_amount": g.target_amount,
            "saved_amount": g.saved_amount,
            "target_months": g.target_months,
            "status": g.status,
            "notes": g.notes,
        }
        for g in rows
    ]


@app.post("/api/affordability/goals", status_code=status.HTTP_201_CREATED)
def add_affordability_goal(
    payload: AffordabilityGoalCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    goal = create_affordability_goal(
        db,
        current_user.id,
        payload.item_name,
        payload.target_amount,
        payload.target_months,
        payload.saved_amount,
        payload.notes,
    )
    record_sync_event(db, current_user.id, "goal", goal.id, "upsert")
    return {
        "id": goal.id,
        "item_name": goal.item_name,
        "target_amount": goal.target_amount,
        "status": goal.status,
    }


@app.post("/api/affordability/remind", status_code=status.HTTP_201_CREATED)
def add_affordability_reminder(
    payload: AffordabilityReminderCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rem = create_affordability_reminder(
        db, current_user.id, payload.item_name, payload.price, payload.days_from_now
    )
    record_sync_event(db, current_user.id, "reminder", rem.id, "upsert")
    return {
        "id": rem.id,
        "item_name": rem.item_name,
        "price": rem.price,
        "remind_at": rem.remind_at.isoformat(),
        "status": rem.status,
    }


@app.get("/api/affordability/reminders/due")
def due_affordability_reminders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = datetime.now(UTC).replace(tzinfo=None)
    rows = (
        db.query(AffordabilityReminder)
        .filter(
            AffordabilityReminder.user_id == current_user.id,
            AffordabilityReminder.status == "PENDING",
            AffordabilityReminder.remind_at <= now,
        )
        .all()
    )
    return [
        {
            "id": r.id,
            "item_name": r.item_name,
            "price": r.price,
            "remind_at": r.remind_at.isoformat(),
            "status": r.status,
        }
        for r in rows
    ]


@app.post("/api/affordability/reminders/{reminder_id}/dismiss")
def dismiss_affordability_reminder(
    reminder_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rem = (
        db.query(AffordabilityReminder)
        .filter(
            AffordabilityReminder.id == reminder_id,
            AffordabilityReminder.user_id == current_user.id,
        )
        .first()
    )
    if not rem:
        raise HTTPException(status_code=404, detail="Reminder not found.")
    rem.status = "DISMISSED"
    rem.updated_at = datetime.utcnow()
    db.commit()
    record_sync_event(db, current_user.id, "reminder", rem.id, "upsert", rem.updated_at)
    return {"dismissed": True, "id": rem.id}


# --- Receipt Scanner ---
def _assign_receipt_category(db: Session, user_id: int, parsed: dict, raw_text: str | None) -> dict:
    cat = categorize_merchant(
        db,
        user_id,
        str(parsed.get("merchant") or parsed.get("shop_name") or ""),
        amount=float(parsed.get("grand_total") or parsed.get("total_amount") or 0.0),
        tx_type="DEBIT",
    )
    if cat == "Other" and raw_text:
        cat = categorize_merchant(
            db,
            user_id,
            raw_text[:300],
            amount=float(parsed.get("grand_total") or parsed.get("total_amount") or 0.0),
            tx_type="DEBIT",
        )
    parsed["category"] = cat
    parsed["suggested_category"] = cat
    return parsed


@app.post("/api/receipts/parse")
def receipt_parse(
    payload: ReceiptParseIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.ocr_text:
        parsed = parse_receipt_text(payload.ocr_text, use_ai=payload.use_ai)
    else:
        parsed = {
            "merchant": payload.shop_name or "Manual Store",
            "shop_name": payload.shop_name or "Manual Store",
            "grand_total": payload.total_amount or 0.0,
            "total_amount": payload.total_amount or 0.0,
            "total_tax": payload.tax_amount or 0.0,
            "tax_amount": payload.tax_amount or 0.0,
            "date": (payload.bill_date or date.today()).isoformat(),
            "bill_date": (payload.bill_date or date.today()).isoformat(),
            "items": payload.items or [],
            "taxes": [],
            "needs_review": False,
            "review_reasons": [],
            "confidence": {},
            "raw_text": "",
        }
    return _assign_receipt_category(db, current_user.id, parsed, payload.ocr_text)


@app.post("/api/receipts/scan-image")
async def receipt_scan_image(
    file: UploadFile | None = File(None),
    files: list[UploadFile] | None = File(None),
    use_ai: bool = Form(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uploads = [u for u in ([file] if file else []) + (files or []) if u is not None]
    if not uploads:
        raise HTTPException(status_code=400, detail="Please upload at least one receipt image.")

    allowed_types = {"image/png", "image/jpeg", "image/jpg", "image/webp", "image/bmp"}
    raw_images: list[bytes] = []
    for u in uploads:
        if u.content_type and u.content_type.lower() not in allowed_types:
            raise HTTPException(status_code=400, detail="Unsupported image format. Use PNG, JPG, or WEBP.")
        raw_bytes = await u.read()
        if not raw_bytes:
            raise HTTPException(status_code=400, detail="Empty image file.")
        if len(raw_bytes) > 10 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="Image too large (max 10 MB).")
        raw_images.append(raw_bytes)

    try:
        if len(raw_images) == 1:
            # Keep extract_text_from_image compatibility for single-image mocks & direct OCR
            ocr_text = extract_text_from_image(raw_images[0])
            parsed = parse_receipt_text(ocr_text, use_ai=use_ai)
        else:
            parsed = scan_receipt_images(raw_images, use_ai=use_ai)
            ocr_text = parsed.get("raw_text", "")
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Could not read receipt image: {exc}")

    parsed["ocr_text"] = ocr_text
    return _assign_receipt_category(db, current_user.id, parsed, ocr_text)


@app.post("/api/receipts/save", status_code=status.HTTP_201_CREATED)
def receipt_save(
    payload: ReceiptSaveIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    receipt, tx = save_approved_receipt(
        db,
        current_user.id,
        shop_name=payload.shop_name,
        total_amount=payload.total_amount,
        tax_amount=payload.tax_amount,
        bill_date=payload.bill_date,
        items=payload.items,
        category=payload.category,
        payment_method=payload.payment_method,
        image_reference=payload.image_reference,
        corrections=payload.corrections,
    )
    record_sync_event(db, current_user.id, "receipt", receipt.id, "upsert")
    record_sync_event(db, current_user.id, "transaction", tx.id, "upsert", tx.updated_at)
    return {"receipt_id": receipt.id, "transaction": _tx_to_dict(tx)}


@app.get("/api/receipts")
def list_receipts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(Receipt)
        .filter(Receipt.user_id == current_user.id)
        .order_by(Receipt.id.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "shop_name": r.shop_name,
            "total_amount": r.total_amount,
            "tax_amount": r.tax_amount,
            "bill_date": r.bill_date.isoformat() if r.bill_date else None,
            "items": r.items or [],
        }
        for r in rows
    ]


# --- Friend Ledger (Shared Money Tracker) ---
@app.get("/api/ledger/summary")
def ledger_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return compute_ledger_summary(db, current_user.id)


@app.get("/api/ledger/people")
def list_ledger_people(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    people = (
        db.query(LedgerPerson)
        .filter(LedgerPerson.user_id == current_user.id)
        .order_by(LedgerPerson.id.asc())
        .all()
    )
    return [compute_person_balance(db, current_user.id, p) for p in people]


@app.post("/api/ledger/people", status_code=status.HTTP_201_CREATED)
def create_ledger_person(
    payload: LedgerPersonCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    person = LedgerPerson(
        user_id=current_user.id,
        name=payload.name.strip(),
        opening_balance=payload.opening_balance,
        opening_date=payload.opening_date or date.today(),
    )
    db.add(person)
    db.commit()
    db.refresh(person)
    record_sync_event(db, current_user.id, "ledger_person", person.id, "upsert", person.updated_at)
    return compute_person_balance(db, current_user.id, person)


@app.put("/api/ledger/people/{person_id}")
def update_ledger_person(
    person_id: int,
    payload: LedgerPersonUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    person = (
        db.query(LedgerPerson)
        .filter(LedgerPerson.id == person_id, LedgerPerson.user_id == current_user.id)
        .first()
    )
    if not person:
        raise HTTPException(status_code=404, detail="Ledger person not found.")
    if payload.name is not None:
        person.name = payload.name.strip()
    if payload.opening_balance is not None:
        person.opening_balance = payload.opening_balance
    if payload.opening_date is not None:
        person.opening_date = payload.opening_date
    person.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(person)
    record_sync_event(db, current_user.id, "ledger_person", person.id, "upsert", person.updated_at)
    return compute_person_balance(db, current_user.id, person)


@app.delete("/api/ledger/people/{person_id}")
def delete_ledger_person(
    person_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    person = (
        db.query(LedgerPerson)
        .filter(LedgerPerson.id == person_id, LedgerPerson.user_id == current_user.id)
        .first()
    )
    if not person:
        raise HTTPException(status_code=404, detail="Ledger person not found.")
    now = datetime.utcnow()
    person.deleted_at = now
    person.updated_at = now
    db.commit()
    record_sync_event(db, current_user.id, "ledger_person", person_id, "delete", now)
    return {"deleted": True, "id": person_id}


@app.get("/api/ledger/people/{person_id}/transactions")
def get_ledger_person_transactions(
    person_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    person = (
        db.query(LedgerPerson)
        .filter(LedgerPerson.id == person_id, LedgerPerson.user_id == current_user.id)
        .first()
    )
    if not person:
        raise HTTPException(status_code=404, detail="Ledger person not found.")
    return compute_person_balance(db, current_user.id, person)


@app.put("/api/transactions/{tx_id}/owner")
def update_transaction_owner(
    tx_id: int,
    payload: TransactionOwnerUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        tx, warning = set_transaction_owner(
            db,
            current_user.id,
            tx_id,
            owner_type=payload.owner_type,
            ledger_person_id=payload.ledger_person_id,
            split_percent=payload.split_percent,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    record_sync_event(db, current_user.id, "transaction", tx.id, "upsert", tx.updated_at)
    return {"transaction": _tx_to_dict(tx), "warning": warning}


@app.post("/api/ledger/bulk-tag")
def ledger_bulk_tag(
    payload: LedgerBulkTagIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Transaction).filter(Transaction.user_id == current_user.id)
    if payload.transaction_ids:
        q = q.filter(Transaction.id.in_(payload.transaction_ids))
    if payload.merchant_filter:
        q = q.filter(Transaction.merchant.ilike(f"%{payload.merchant_filter.strip()}%"))
    if payload.category_filter:
        q = q.filter(Transaction.category == payload.category_filter)
    if payload.only_unassigned:
        q = q.filter(Transaction.owner_type.is_(None))

    rows = q.all()
    if payload.owner_type in {"PERSON", "SHARED"}:
        if not payload.ledger_person_id:
            raise HTTPException(status_code=400, detail="ledger_person_id is required.")
        person = (
            db.query(LedgerPerson)
            .filter(
                LedgerPerson.id == payload.ledger_person_id,
                LedgerPerson.user_id == current_user.id,
            )
            .first()
        )
        if not person:
            raise HTTPException(status_code=404, detail="Ledger person not found.")

    for t in rows:
        t.owner_type = payload.owner_type
        if payload.owner_type == "MINE":
            t.ledger_person_id = None
            t.split_percent = 50.0
        else:
            t.ledger_person_id = payload.ledger_person_id
            t.split_percent = (
                payload.split_percent if payload.owner_type == "SHARED" else 100.0
            )
        t.updated_at = datetime.utcnow()
    db.commit()
    for t in rows:
        record_sync_event(db, current_user.id, "transaction", t.id, "upsert", t.updated_at)
    return {"updated": len(rows)}


@app.get("/api/ledger/rules")
def list_ledger_rules(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(LedgerRule)
        .filter(LedgerRule.user_id == current_user.id)
        .order_by(LedgerRule.id.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "ledger_person_id": r.ledger_person_id,
            "match_type": r.match_type,
            "match_value": r.match_value,
            "owner_type": r.owner_type,
            "split_percent": r.split_percent,
        }
        for r in rows
    ]


@app.post("/api/ledger/rules", status_code=status.HTTP_201_CREATED)
def create_ledger_rule(
    payload: LedgerRuleCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    person = (
        db.query(LedgerPerson)
        .filter(
            LedgerPerson.id == payload.ledger_person_id,
            LedgerPerson.user_id == current_user.id,
        )
        .first()
    )
    if not person:
        raise HTTPException(status_code=404, detail="Ledger person not found.")

    rule = LedgerRule(
        user_id=current_user.id,
        ledger_person_id=payload.ledger_person_id,
        match_type=payload.match_type,
        match_value=payload.match_value.strip(),
        owner_type=payload.owner_type,
        split_percent=payload.split_percent
        if payload.owner_type == "SHARED"
        else 100.0,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)

    applied_count = 0
    if payload.apply_to_existing:
        applied_count = apply_rule_to_existing_transactions(db, current_user.id, rule)

    record_sync_event(db, current_user.id, "ledger_rule", rule.id, "upsert", rule.updated_at)
    return {
        "id": rule.id,
        "ledger_person_id": rule.ledger_person_id,
        "match_type": rule.match_type,
        "match_value": rule.match_value,
        "owner_type": rule.owner_type,
        "split_percent": rule.split_percent,
        "applied_to_existing": applied_count,
    }


@app.delete("/api/ledger/rules/{rule_id}")
def delete_ledger_rule(
    rule_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rule = (
        db.query(LedgerRule)
        .filter(LedgerRule.id == rule_id, LedgerRule.user_id == current_user.id)
        .first()
    )
    if not rule:
        raise HTTPException(status_code=404, detail="Ledger rule not found.")
    now = datetime.utcnow()
    rule.deleted_at = now
    rule.updated_at = now
    db.commit()
    record_sync_event(db, current_user.id, "ledger_rule", rule_id, "delete", now)
    return {"deleted": True, "id": rule_id}


# --- Sync & Realtime WebSocket ---
@app.get("/api/sync/changes")
def sync_changes(
    cursor: int | None = Query(default=None, ge=0),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=200, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_changes_since(db, current_user.id, cursor, page=page, page_size=page_size)


@app.post("/api/sync/push")
def sync_push(
    payload: dict,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Apply batched offline mutations with idempotency and last-write-wins conflict reporting."""
    ops = payload.get("operations") or []
    applied: list[dict] = []
    conflicts: list[dict] = []

    for op in ops:
        entity = op.get("entity")
        action = op.get("action")
        data = op.get("data") or {}
        idem_key = op.get("idempotency_key") or op.get("client_uuid")
        client_uuid = op.get("client_uuid") or data.get("client_uuid")

        if entity == "transaction":
            if action == "create":
                tx_payload = TransactionCreate(**{**data, "client_uuid": client_uuid})
                res = create_transaction(
                    tx_payload,
                    idempotency_key=idem_key,
                    current_user=current_user,
                    db=db,
                )
                applied.append({"entity": "transaction", "action": "create", "record": res})
            elif action == "update":
                tx_id = int(op.get("id") or data.get("id"))
                upd = TransactionUpdate(
                    **{
                        k: v
                        for k, v in data.items()
                        if k != "id"
                    },
                    base_updated_at=op.get("base_updated_at"),
                    client_updated_at=op.get("client_updated_at"),
                )
                res = _update_tx_impl(tx_id, upd, current_user, db)
                if res.get("conflict"):
                    conflicts.append(res["conflict"])
                applied.append({"entity": "transaction", "action": "update", "record": res})
            elif action == "delete":
                tx_id = int(op.get("id") or data.get("id"))
                tx = (
                    db.query(Transaction)
                    .filter(Transaction.id == tx_id, Transaction.user_id == current_user.id)
                    .first()
                )
                if tx:
                    now = datetime.utcnow()
                    tx.deleted_at = now
                    tx.updated_at = now
                    db.commit()
                    record_sync_event(db, current_user.id, "transaction", tx_id, "delete", now)
                applied.append({"entity": "transaction", "action": "delete", "id": tx_id})

    snap = get_changes_since(db, current_user.id, cursor=payload.get("cursor"))
    return {"applied": applied, "conflicts": conflicts, "cursor": snap["cursor"]}


@app.websocket("/ws/events")
async def websocket_events(websocket: WebSocket, token: str | None = Query(default=None)):
    raw_token = token
    if not raw_token:
        auth_hdr = websocket.headers.get("authorization", "")
        if auth_hdr.lower().startswith("bearer "):
            raw_token = auth_hdr[7:].strip()

    if not raw_token:
        await websocket.close(code=1008)
        return

    try:
        payload = decode_token(raw_token)
        user_id = int(payload["user_id"])
    except Exception:
        await websocket.close(code=1008)
        return

    await event_bus.connect(user_id, websocket)
    try:
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_text('{"type":"pong"}')
    except WebSocketDisconnect:
        event_bus.disconnect(user_id, websocket)
    except Exception:
        event_bus.disconnect(user_id, websocket)


# --- Safety Center ---
@app.get("/api/safety/settings")
def get_safety_settings(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = get_or_create_safety_settings(db, current_user.id)
    rf = compute_runway_and_fund(db, current_user, row)
    return {
        "target_months": row.target_months,
        "essential_categories": rf["essential_categories"],
        "monthly_essentials_override": row.monthly_essentials_override,
        "emergency_pot_balance": rf["emergency_pot"],
        "emergency_mode": rf["emergency_mode"],
        "emergency_mode_activated_at": rf["emergency_mode_activated_at"],
        "disclaimer": SAFETY_DISCLAIMER,
    }


@app.put("/api/safety/settings")
def put_safety_settings(
    payload: SafetySettingsUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = update_safety_settings(
        db,
        current_user.id,
        target_months=payload.target_months,
        essential_categories=payload.essential_categories,
        monthly_essentials_override=payload.monthly_essentials_override,
    )
    rf = compute_runway_and_fund(db, current_user, row)
    event_bus.publish_from_sync(current_user.id, "safety", row.id, "upsert")
    return {
        "target_months": row.target_months,
        "essential_categories": rf["essential_categories"],
        "monthly_essentials_override": row.monthly_essentials_override,
        "emergency_pot_balance": rf["emergency_pot"],
        "emergency_mode": rf["emergency_mode"],
        "disclaimer": SAFETY_DISCLAIMER,
    }


@app.get("/api/forecast/monthly")
def get_monthly_forecast(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_or_create_safety_settings(db, current_user.id)
    rf = compute_runway_and_fund(db, current_user, settings)
    return compute_monthly_forecast(
        db,
        current_user,
        my_cash=rf["my_cash"],
        monthly_essentials=rf["monthly_essentials"],
    )


@app.get("/api/safety/summary")
def get_safety_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_or_create_safety_settings(db, current_user.id)
    rf = compute_runway_and_fund(db, current_user, settings)
    forecast = compute_monthly_forecast(
        db,
        current_user,
        my_cash=rf["my_cash"],
        monthly_essentials=rf["monthly_essentials"],
    )
    risk = compute_risk_score(db, current_user, settings, forecast=forecast)
    alerts = evaluate_and_create_alerts(db, current_user, rf, risk, forecast)
    return {
        "status": risk["status"],
        "runway": rf,
        "risk": risk,
        "forecast": forecast,
        "alerts": alerts,
        "unread_alerts": sum(1 for a in alerts if not a["is_read"]),
        "disclaimer": SAFETY_DISCLAIMER,
    }


@app.get("/api/safety/risk/history")
def get_safety_risk_history(
    days: int = Query(default=90, ge=7, le=365),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cutoff = date.today() - timedelta(days=days)
    rows = (
        db.query(RiskSnapshot)
        .filter(
            RiskSnapshot.user_id == current_user.id,
            RiskSnapshot.snapshot_date >= cutoff,
        )
        .order_by(RiskSnapshot.snapshot_date.asc())
        .all()
    )
    return {
        "days": days,
        "history": [
            {
                "date": r.snapshot_date.isoformat(),
                "score": r.score,
                "level": r.level,
                "runway_months": r.runway_months,
            }
            for r in rows
        ],
        "disclaimer": SAFETY_DISCLAIMER,
    }


@app.post("/api/safety/emergency-mode")
def post_emergency_mode(
    payload: EmergencyModeToggle,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = toggle_emergency_mode(db, current_user, payload.enabled)
    event_bus.publish_from_sync(current_user.id, "safety", row.id, "upsert")
    return compute_emergency_plan(db, current_user, row)


@app.get("/api/safety/emergency-plan")
def get_emergency_plan(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = get_or_create_safety_settings(db, current_user.id)
    return compute_emergency_plan(db, current_user, row)


@app.post("/api/safety/need-cash")
def post_need_cash(
    payload: NeedCashIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return compute_need_cash_now(db, current_user, payload.amount, payload.deadline_days)


@app.post("/api/safety/pot/contribute")
def post_pot_contribute(
    payload: PotContributeIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        row = contribute_to_pot(db, current_user, payload.amount)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    event_bus.publish_from_sync(current_user.id, "safety", row.id, "upsert")
    return compute_runway_and_fund(db, current_user, row)


@app.post("/api/safety/pot/withdraw")
def post_pot_withdraw(
    payload: PotWithdrawIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        row, tx = withdraw_from_pot(
            db,
            current_user,
            payload.amount,
            payload.reason,
            payload.confirmed,
            notes=payload.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    record_sync_event(db, current_user.id, "transaction", tx.id, "upsert")
    event_bus.publish_from_sync(current_user.id, "safety", row.id, "upsert")
    return {
        "runway": compute_runway_and_fund(db, current_user, row),
        "transaction_id": tx.id,
        "category": tx.category,
        "disclaimer": SAFETY_DISCLAIMER,
    }


@app.get("/api/safety/alerts")
def get_safety_alerts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(SafetyAlert)
        .filter(SafetyAlert.user_id == current_user.id)
        .order_by(SafetyAlert.alert_date.desc(), SafetyAlert.id.desc())
        .limit(50)
        .all()
    )
    return {
        "alerts": [
            {
                "id": a.id,
                "trigger_key": a.trigger_key,
                "alert_date": a.alert_date.isoformat(),
                "severity": a.severity,
                "title": a.title,
                "message": a.message,
                "is_read": a.is_read,
            }
            for a in rows
        ],
        "unread_count": sum(1 for a in rows if not a.is_read),
    }


@app.post("/api/safety/alerts/{alert_id}/read")
def mark_safety_alert_read(
    alert_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(SafetyAlert)
        .filter(SafetyAlert.id == alert_id, SafetyAlert.user_id == current_user.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Alert not found.")
    row.is_read = True
    db.commit()
    return {"id": row.id, "is_read": True}

