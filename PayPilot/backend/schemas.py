from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field


# --- Auth & Profile ---
class UserRegister(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: EmailStr
    phone: str = Field(..., min_length=6, max_length=20)
    password: str = Field(..., min_length=6, max_length=128)


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    name: str
    email: str


class FinanceProfileUpdate(BaseModel):
    monthly_income: float | None = Field(None, ge=0)
    fixed_expenses: float | None = Field(None, ge=0)
    emergency_fund: float | None = Field(None, ge=0)
    monthly_budget: float | None = Field(None, ge=0)
    savings_goal: float | None = Field(None, ge=0)


class FinanceProfileOut(BaseModel):
    id: int
    name: str
    email: str
    phone: str
    monthly_income: float | None = None
    fixed_expenses: float | None = None
    emergency_fund: float | None = None
    monthly_budget: float | None = None
    savings_goal: float | None = None
    current_streak: int = 0
    profile_incomplete: bool = True
    missing_fields: list[str] = []


# --- Transactions ---
class TransactionCreate(BaseModel):
    amount: float = Field(..., gt=0)
    category: str | None = Field(None, max_length=80)
    merchant: str = Field(..., min_length=1, max_length=200)
    payment_method: str = Field("UPI", max_length=60)
    transaction_date: date | None = None
    notes: str | None = None
    is_recurring: bool = False
    tx_type: Literal["DEBIT", "CREDIT"] = "DEBIT"
    reference_id: str | None = Field(None, max_length=120)
    owner_type: Literal["MINE", "PERSON", "SHARED"] | None = "MINE"
    ledger_person_id: int | None = None
    split_percent: float = Field(50.0, ge=0, le=100)
    client_uuid: str | None = Field(None, max_length=64)


class TransactionUpdate(BaseModel):
    amount: float | None = Field(None, gt=0)
    category: str | None = Field(None, max_length=80)
    merchant: str | None = Field(None, min_length=1, max_length=200)
    payment_method: str | None = Field(None, max_length=60)
    transaction_date: date | None = None
    notes: str | None = None
    is_recurring: bool | None = None
    tx_type: Literal["DEBIT", "CREDIT"] | None = None
    reference_id: str | None = Field(None, max_length=120)
    apply_category_to_past: bool = False
    base_updated_at: datetime | None = None
    client_updated_at: datetime | None = None


class TransactionOut(BaseModel):
    id: int
    user_id: int
    amount: float
    category: str
    merchant: str
    payment_method: str
    transaction_date: date
    notes: str | None = None
    is_recurring: bool
    receipt_id: int | None = None
    tx_type: str = "DEBIT"
    reference_id: str | None = None
    owner_type: str | None = None
    ledger_person_id: int | None = None
    split_percent: float = 50.0
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None
    client_uuid: str | None = None
    conflict: dict[str, Any] | None = None


# --- Bank Accounts ---
class BankAccountCreate(BaseModel):
    bank_name: str = Field(..., min_length=2, max_length=120)
    account_number_mask: str = Field(..., min_length=4, max_length=32)
    account_type: str = Field("Savings", max_length=40)
    ifsc_code: str | None = Field(None, max_length=20)
    upi_id: str | None = Field(None, max_length=120)
    balance: float = Field(0.0, ge=0)


class BankAccountOut(BaseModel):
    id: int
    bank_name: str
    account_number_mask: str
    account_type: str
    ifsc_code: str | None = None
    upi_id: str | None = None
    balance: float
    last_synced: datetime | None = None


# --- Budgets ---
class BudgetCreate(BaseModel):
    category: str = Field(..., min_length=1, max_length=80)
    limit_amount: float = Field(..., gt=0)
    alerts_enabled: bool = True
    month_year: str | None = Field(None, pattern=r"^\d{4}-\d{2}$")
    client_uuid: str | None = Field(None, max_length=64)


class BudgetOut(BaseModel):
    id: int
    category: str
    limit_amount: float
    spent_amount: float = 0.0
    percent_used: float = 0.0
    alert_level: str | None = None
    alerts_enabled: bool
    month_year: str


# --- Chat ---
class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)


class ChatResponse(BaseModel):
    reply: str
    added_transaction: TransactionOut | None = None


# --- SMS Reader ---
class SmsMessageIn(BaseModel):
    sender_id: str = Field("", max_length=40)
    message: str = Field(..., min_length=1, max_length=2000)
    received_at: datetime | None = None


class SmsBatchIn(BaseModel):
    messages: list[SmsMessageIn] = Field(..., max_length=200)


class SmsConfirmIn(BaseModel):
    merchant: str | None = Field(None, max_length=200)
    amount: float | None = Field(None, gt=0)
    category: str | None = Field(None, max_length=80)
    tx_type: Literal["DEBIT", "CREDIT"] | None = None
    payment_method: str | None = Field(None, max_length=60)


# --- Categories ---
class CategoryCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=40)


class AutoCategorizeIn(BaseModel):
    merchant: str = Field(..., min_length=1, max_length=200)
    amount: float | None = Field(None, ge=0)


class CategoryRuleCreate(BaseModel):
    merchant_name: str = Field(..., min_length=1, max_length=200)
    category: str = Field(..., min_length=1, max_length=80)
    apply_to_existing: bool = False


# --- Affordability ---
class AffordabilityCheckIn(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)


class AffordabilityGoalCreate(BaseModel):
    item_name: str = Field(..., min_length=1, max_length=200)
    target_amount: float = Field(..., gt=0)
    target_months: int = Field(1, ge=1, le=60)
    saved_amount: float = Field(0.0, ge=0)
    notes: str | None = None


class AffordabilityReminderCreate(BaseModel):
    item_name: str = Field(..., min_length=1, max_length=200)
    price: float = Field(..., gt=0)
    days_from_now: int = Field(7, ge=1, le=365)


# --- Receipt Scanner ---
class ReceiptParseIn(BaseModel):
    ocr_text: str | None = None
    image_base64: str | None = None
    shop_name: str | None = None
    total_amount: float | None = Field(None, gt=0)
    tax_amount: float | None = Field(0.0, ge=0)
    bill_date: date | None = None
    items: list[dict[str, Any]] | None = None
    use_ai: bool = False


class ReceiptSaveIn(BaseModel):
    shop_name: str = Field(..., min_length=1, max_length=200)
    total_amount: float = Field(..., gt=0)
    tax_amount: float = Field(0.0, ge=0)
    bill_date: date | None = None
    items: list[dict[str, Any]] = []
    taxes: list[dict[str, Any]] = []
    category: str | None = None
    payment_method: str = "UPI"
    image_reference: str | None = None
    corrections: list[dict[str, Any]] = []


# --- Friend Ledger ---
class LedgerPersonCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    opening_balance: float = 0.0
    opening_date: date | None = None


class LedgerPersonUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    opening_balance: float | None = None
    opening_date: date | None = None


class TransactionOwnerUpdate(BaseModel):
    owner_type: Literal["MINE", "PERSON", "SHARED"]
    ledger_person_id: int | None = None
    split_percent: float = Field(50.0, ge=0, le=100)


class LedgerBulkTagIn(BaseModel):
    transaction_ids: list[int] | None = None
    merchant_filter: str | None = None
    category_filter: str | None = None
    only_unassigned: bool = False
    owner_type: Literal["MINE", "PERSON", "SHARED"]
    ledger_person_id: int | None = None
    split_percent: float = Field(50.0, ge=0, le=100)


class LedgerRuleCreate(BaseModel):
    ledger_person_id: int
    match_type: Literal["UPI_ID", "NAME", "MERCHANT"] = "MERCHANT"
    match_value: str = Field(..., min_length=1, max_length=200)
    owner_type: Literal["PERSON", "SHARED"] = "PERSON"
    split_percent: float = Field(50.0, ge=0, le=100)
    apply_to_existing: bool = False


# --- Safety Center ---
class SafetySettingsUpdate(BaseModel):
    target_months: int | None = Field(None, ge=3, le=12)
    essential_categories: list[str] | None = None
    monthly_essentials_override: float | None = Field(None, ge=0)


class EmergencyModeToggle(BaseModel):
    enabled: bool


class NeedCashIn(BaseModel):
    amount: float = Field(..., gt=0)
    deadline_days: int = Field(7, ge=1, le=365)


class PotContributeIn(BaseModel):
    amount: float = Field(..., gt=0)


class PotWithdrawIn(BaseModel):
    amount: float = Field(..., gt=0)
    reason: Literal["Medical", "Job loss", "Urgent travel", "Other"]
    confirmed: bool = True
    notes: str | None = Field(None, max_length=250)
