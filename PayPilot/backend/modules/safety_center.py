"""
Core deterministic logic for PayPilot Safety Center:
  - Part 1: Emergency Fund, Emergency Pot, Emergency Mode & Plan, "I need cash now"
  - Part 2: Transparent Rule-Based Financial Risk Score (0..100) + 90-day snapshots
  - Alerts: Deduplicated in-app alerts + real-time WebSocket notification
  - Optional AI explanation with strict numeric & contradiction guard
"""

from __future__ import annotations

import calendar
import math
import re
from datetime import UTC, date, datetime, timedelta
from typing import Any

import numpy as np
from sqlalchemy.orm import Session

from ai_analytics import EXPENSE_FILTER, _month_range, _shift_month, format_inr
from models import (
    BankAccount,
    Budget,
    RiskSnapshot,
    SafetyAlert,
    SafetySettings,
    Transaction,
    User,
)
from modules.ai_client import ai_client
from modules.friend_ledger import compute_ledger_summary, effective_user_expense
from modules.safety_config import (
    ALERT_FUND_PROGRESS_PCT,
    ALERT_LOW_BALANCE_DAYS,
    ALERT_RUNWAY_MONTHS,
    DEFAULT_ESSENTIAL_CATEGORIES,
    DEFAULT_TARGET_MONTHS,
    MAX_TARGET_MONTHS,
    MIN_TARGET_MONTHS,
    RISK_LEVELS,
    RISK_THRESHOLDS,
    RISK_WEIGHTS,
    SAFETY_DISCLAIMER,
    WITHDRAWAL_REASONS,
)
from modules.safety_forecast import compute_monthly_forecast


def get_or_create_safety_settings(db: Session, user_id: int) -> SafetySettings:
    row = db.query(SafetySettings).filter(SafetySettings.user_id == user_id).first()
    if row is None:
        row = SafetySettings(
            user_id=user_id,
            target_months=DEFAULT_TARGET_MONTHS,
            essential_categories=list(DEFAULT_ESSENTIAL_CATEGORIES),
            monthly_essentials_override=None,
            emergency_pot_balance=0.0,
            emergency_mode=False,
            emergency_mode_activated_at=None,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    elif not row.essential_categories:
        row.essential_categories = list(DEFAULT_ESSENTIAL_CATEGORIES)
        db.commit()
        db.refresh(row)
    return row


def update_safety_settings(
    db: Session,
    user_id: int,
    target_months: int | None = None,
    essential_categories: list[str] | None = None,
    monthly_essentials_override: float | None = None,
    clear_override: bool = False,
) -> SafetySettings:
    row = get_or_create_safety_settings(db, user_id)
    if target_months is not None:
        row.target_months = max(MIN_TARGET_MONTHS, min(MAX_TARGET_MONTHS, int(target_months)))
    if essential_categories is not None:
        cleaned = [c.strip() for c in essential_categories if c and c.strip()]
        if cleaned:
            row.essential_categories = cleaned
    if clear_override:
        row.monthly_essentials_override = None
    elif monthly_essentials_override is not None:
        row.monthly_essentials_override = round(max(0.0, float(monthly_essentials_override)), 2)
    row.updated_at = datetime.now(UTC).replace(tzinfo=None)
    db.commit()
    db.refresh(row)
    return row


def _user_has_bank_accounts(db: Session, user_id: int) -> bool:
    return db.query(BankAccount.id).filter(BankAccount.user_id == user_id).first() is not None


def check_safety_profile_completeness(db: Session, user: User) -> tuple[bool, list[str]]:
    """Return (is_incomplete, missing_fields). Never allow missing data to look low-risk."""
    missing: list[str] = []
    if user.monthly_income is None:
        missing.append("monthly_income")
    if user.fixed_expenses is None:
        missing.append("fixed_expenses")
    has_banks = _user_has_bank_accounts(db, user.id)
    if user.emergency_fund is None and not has_banks:
        missing.append("savings")
    return (len(missing) > 0, missing)


def compute_my_money(db: Session, user: User, settings: SafetySettings) -> dict[str, float]:
    """
    Compute user's own money, strictly excluding Friend Ledger balances.
    my_cash = bank balance - all people balances (or user.emergency_fund - people balances if no bank rows).
    emergency_pot is tracked separately and locked from spendable affordability.
    """
    ledger = compute_ledger_summary(db, user.id)
    people_bal = float(ledger.get("total_people_balance", 0.0) or 0.0)
    has_banks = _user_has_bank_accounts(db, user.id)
    if has_banks:
        my_cash = round(max(0.0, float(ledger.get("user_own_money", 0.0))), 2)
    else:
        raw_savings = float(user.emergency_fund or 0.0)
        my_cash = round(max(0.0, raw_savings - max(0.0, people_bal)), 2)

    pot = round(max(0.0, float(settings.emergency_pot_balance or 0.0)), 2)
    available_savings = round(my_cash + pot, 2)
    return {
        "my_cash": my_cash,
        "emergency_pot": pot,
        "available_savings": available_savings,
        "people_balance_excluded": round(people_bal, 2),
    }


def _avg_essential_spend_3m(
    db: Session, user_id: int, essential_categories: list[str], today: date
) -> float:
    ess_set = {c.strip().lower() for c in essential_categories}
    ninety_days_ago = today - timedelta(days=90)
    rows = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            EXPENSE_FILTER,
            Transaction.transaction_date >= ninety_days_ago,
            Transaction.transaction_date <= today,
        )
        .all()
    )
    total = sum(
        effective_user_expense(t)
        for t in rows
        if (t.category or "Other").strip().lower() in ess_set
    )
    return round(total / 3.0, 2)


def compute_monthly_essentials(
    db: Session, user: User, settings: SafetySettings, today: date | None = None
) -> dict[str, float]:
    today = today or date.today()
    fixed = float(user.fixed_expenses or 0.0)
    ess_cats = settings.essential_categories or list(DEFAULT_ESSENTIAL_CATEGORIES)
    avg_ess_3m = _avg_essential_spend_3m(db, user.id, ess_cats, today)
    computed = round(max(1.0, fixed + avg_ess_3m), 2) if (fixed + avg_ess_3m) > 0 else 0.0
    override = settings.monthly_essentials_override
    effective = round(float(override), 2) if (override is not None and override > 0) else computed
    return {
        "fixed_expenses": round(fixed, 2),
        "avg_essential_spend_3m": avg_ess_3m,
        "computed_monthly_essentials": computed,
        "monthly_essentials": effective,
    }


def _avg_monthly_surplus(db: Session, user: User, today: date) -> float:
    income = float(user.monthly_income or 0.0)
    fixed = float(user.fixed_expenses or 0.0)
    ninety_days_ago = today - timedelta(days=90)
    rows = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user.id,
            EXPENSE_FILTER,
            Transaction.transaction_date >= ninety_days_ago,
            Transaction.transaction_date <= today,
        )
        .all()
    )
    avg_spend = sum(effective_user_expense(t) for t in rows) / 3.0
    return round(income - fixed - avg_spend, 2)


def compute_runway_and_fund(
    db: Session, user: User, settings: SafetySettings, today: date | None = None
) -> dict[str, Any]:
    today = today or date.today()
    money = compute_my_money(db, user, settings)
    ess_info = compute_monthly_essentials(db, user, settings, today)
    monthly_essentials = ess_info["monthly_essentials"]

    if monthly_essentials > 0:
        runway_months = round(money["available_savings"] / monthly_essentials, 2)
        runway_days = int(round(runway_months * 30.0))
    else:
        runway_months = 0.0
        runway_days = 0

    target_amount = round(settings.target_months * monthly_essentials, 2)
    current_for_target = money["available_savings"]
    gap = round(max(0.0, target_amount - current_for_target), 2)
    progress_pct = (
        round(min(100.0, (current_for_target / target_amount) * 100.0), 1)
        if target_amount > 0
        else 0.0
    )
    avg_surplus = _avg_monthly_surplus(db, user, today)
    months_to_target = (
        math.ceil(gap / avg_surplus) if (gap > 0 and avg_surplus > 0) else (0 if gap == 0 else None)
    )

    return {
        **money,
        **ess_info,
        "target_months": settings.target_months,
        "essential_categories": settings.essential_categories or list(DEFAULT_ESSENTIAL_CATEGORIES),
        "monthly_essentials_override": settings.monthly_essentials_override,
        "runway_months": runway_months,
        "runway_days": runway_days,
        "emergency_fund_target": target_amount,
        "emergency_fund_progress_pct": progress_pct,
        "emergency_fund_gap": gap,
        "avg_monthly_surplus": avg_surplus,
        "months_to_target": months_to_target,
        "emergency_mode": bool(settings.emergency_mode),
        "emergency_mode_activated_at": (
            settings.emergency_mode_activated_at.isoformat()
            if settings.emergency_mode_activated_at
            else None
        ),
    }


def contribute_to_pot(db: Session, user: User, amount: float) -> SafetySettings:
    if amount <= 0:
        raise ValueError("Contribution amount must be positive.")
    settings = get_or_create_safety_settings(db, user.id)
    settings.emergency_pot_balance = round(float(settings.emergency_pot_balance or 0.0) + float(amount), 2)
    settings.updated_at = datetime.now(UTC).replace(tzinfo=None)
    db.commit()
    db.refresh(settings)
    return settings


def withdraw_from_pot(
    db: Session,
    user: User,
    amount: float,
    reason: str,
    confirmed: bool,
    notes: str | None = None,
) -> tuple[SafetySettings, Transaction]:
    if not confirmed:
        raise ValueError("Withdrawal confirmation is required.")
    if reason not in WITHDRAWAL_REASONS:
        raise ValueError(f"Reason must be one of: {', '.join(WITHDRAWAL_REASONS)}")
    settings = get_or_create_safety_settings(db, user.id)
    bal = float(settings.emergency_pot_balance or 0.0)
    if amount <= 0 or amount > bal:
        raise ValueError("Insufficient emergency pot balance.")

    settings.emergency_pot_balance = round(bal - float(amount), 2)
    settings.updated_at = datetime.now(UTC).replace(tzinfo=None)

    tx = Transaction(
        user_id=user.id,
        amount=round(float(amount), 2),
        category="Emergency",
        merchant=f"Emergency Withdrawal ({reason})",
        payment_method="Bank",
        transaction_date=date.today(),
        notes=notes or f"Emergency pot withdrawal: {reason}",
        is_recurring=False,
        tx_type="DEBIT",
        owner_type="MINE",
    )
    db.add(tx)
    db.commit()
    db.refresh(settings)
    db.refresh(tx)
    return settings, tx


def toggle_emergency_mode(db: Session, user: User, enabled: bool) -> SafetySettings:
    settings = get_or_create_safety_settings(db, user.id)
    settings.emergency_mode = bool(enabled)
    settings.emergency_mode_activated_at = (
        datetime.now(UTC).replace(tzinfo=None) if enabled else None
    )
    settings.updated_at = datetime.now(UTC).replace(tzinfo=None)
    db.commit()
    db.refresh(settings)
    return settings


def _upcoming_bills_list(
    db: Session, user_id: int, essential_categories: list[str], today: date
) -> list[dict[str, Any]]:
    """Detect recurring bills from previous month not yet paid this month, ordered essential-first then due date."""
    start_m, end_m = _month_range(today.year, today.month)
    prev_end = start_m - timedelta(days=1)
    prev_start = date(prev_end.year, prev_end.month, 1)

    prev_rec = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            EXPENSE_FILTER,
            Transaction.is_recurring.is_(True),
            Transaction.transaction_date >= prev_start,
            Transaction.transaction_date <= prev_end,
        )
        .all()
    )
    paid_merchants = {
        (t.merchant or "").strip().lower()
        for t in db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            EXPENSE_FILTER,
            Transaction.transaction_date >= start_m,
            Transaction.transaction_date <= today,
        )
        .all()
    }
    ess_set = {c.strip().lower() for c in essential_categories}
    sub_keywords = ("netflix", "spotify", "prime", "hotstar", "youtube", "gym", "subscription", "ott", "apple", "icloud")

    bills: list[dict[str, Any]] = []
    for t in prev_rec:
        m_low = (t.merchant or "").strip().lower()
        if m_low in paid_merchants:
            continue
        amt = effective_user_expense(t)
        if amt <= 0:
            continue
        due_day = min(t.transaction_date.day, end_m.day)
        due_d = date(today.year, today.month, due_day)
        if due_d < today:
            due_d = today
        is_ess = (t.category or "Other").strip().lower() in ess_set
        is_sub = (not is_ess) and (
            any(k in m_low for k in sub_keywords)
            or (t.category or "").strip().lower() in {"entertainment", "subscriptions"}
        )
        bills.append({
            "merchant": t.merchant,
            "category": t.category or "Bills",
            "amount": round(amt, 2),
            "due_date": due_d.isoformat(),
            "is_essential": is_ess,
            "is_pausable_subscription": is_sub,
        })

    bills.sort(key=lambda b: (0 if b["is_essential"] else 1, b["due_date"]))
    return bills


def compute_emergency_plan(
    db: Session, user: User, settings: SafetySettings, today: date | None = None
) -> dict[str, Any]:
    today = today or date.today()
    rf = compute_runway_and_fund(db, user, settings, today)
    ess_cats = rf["essential_categories"]
    ess_set = {c.strip().lower() for c in ess_cats}

    bills = _upcoming_bills_list(db, user.id, ess_cats, today)
    upcoming_ess_bills = round(sum(b["amount"] for b in bills if b["is_essential"]), 2)

    # Days until next income (assumed 1st of next month if monthly_income > 0), else runway_days
    if (user.monthly_income or 0.0) > 0:
        ny, nm = _shift_month(today.year, today.month, 1)
        next_income_date = date(ny, nm, 1)
        days_until_income = max(1, (next_income_date - today).days)
    else:
        days_until_income = max(1, rf["runway_days"])

    daily_limit = round(
        max(0.0, (rf["my_cash"] - upcoming_ess_bills) / max(1, days_until_income)),
        2,
    )

    # Non-essential categories from last 3 months (NEVER cut essential categories)
    ninety_days_ago = today - timedelta(days=90)
    rows = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user.id,
            EXPENSE_FILTER,
            Transaction.transaction_date >= ninety_days_ago,
            Transaction.transaction_date <= today,
        )
        .all()
    )
    non_ess_totals: dict[str, float] = {}
    for t in rows:
        cat = (t.category or "Other").strip()
        if cat.lower() in ess_set:
            continue
        amt = effective_user_expense(t)
        if amt > 0:
            non_ess_totals[cat] = non_ess_totals.get(cat, 0.0) + amt

    non_essential_cuts: list[dict[str, Any]] = []
    total_cut_50 = 0.0
    total_cut_100 = 0.0
    for cat, tot in sorted(non_ess_totals.items(), key=lambda x: x[1], reverse=True):
        monthly_avg = round(tot / 3.0, 2)
        s50 = round(monthly_avg * 0.5, 2)
        s100 = round(monthly_avg, 2)
        total_cut_50 += s50
        total_cut_100 += s100
        non_essential_cuts.append({
            "category": cat,
            "monthly_average": monthly_avg,
            "save_50_pct": s50,
            "save_100_pct": s100,
        })

    runway_before = rf["runway_months"]
    me = rf["monthly_essentials"]
    runway_after_50 = round((rf["available_savings"] + total_cut_50) / me, 2) if me > 0 else 0.0
    runway_after_100 = round((rf["available_savings"] + total_cut_100) / me, 2) if me > 0 else 0.0

    non_ess_budgets = [
        {"category": b.category, "monthly_limit": b.limit_amount, "status": "paused"}
        for b in db.query(Budget).filter(Budget.user_id == user.id).all()
        if (b.category or "").strip().lower() not in ess_set
    ]

    return {
        "emergency_mode": bool(settings.emergency_mode),
        "activated_at": rf["emergency_mode_activated_at"],
        "essentials_only_monthly_budget": rf["monthly_essentials"],
        "daily_spending_limit": daily_limit,
        "days_until_next_income": days_until_income,
        "upcoming_essential_bills": upcoming_ess_bills,
        "non_essential_cuts": non_essential_cuts,
        "runway_before_cuts": runway_before,
        "runway_after_50_pct_cuts": runway_after_50,
        "runway_after_100_pct_cuts": runway_after_100,
        "upcoming_bills": bills,
        "paused_items": {
            "savings_goal_contributions": "paused",
            "non_essential_budgets": non_ess_budgets,
        },
        "disclaimer": SAFETY_DISCLAIMER,
    }


def compute_need_cash_now(
    db: Session, user: User, amount: float, deadline_days: int, today: date | None = None
) -> dict[str, Any]:
    today = today or date.today()
    settings = get_or_create_safety_settings(db, user.id)
    plan = compute_emergency_plan(db, user, settings, today)
    rf = compute_runway_and_fund(db, user, settings, today)

    pot = rf["emergency_pot"]
    above_one_month = round(max(0.0, rf["my_cash"] - rf["monthly_essentials"]), 2)
    monthly_cuts = round(sum(c["save_100_pct"] for c in plan["non_essential_cuts"]), 2)
    deadline_factor = min(1.0, max(1, int(deadline_days)) / 30.0)
    cuts_available = round(monthly_cuts * deadline_factor, 2)

    remaining = float(amount)
    use_pot = round(min(remaining, pot), 2)
    remaining = round(max(0.0, remaining - use_pot), 2)
    use_savings = round(min(remaining, above_one_month), 2)
    remaining = round(max(0.0, remaining - use_savings), 2)
    use_cuts = round(min(remaining, cuts_available), 2)
    remaining = round(max(0.0, remaining - use_cuts), 2)

    daily_target = round(remaining / max(1, int(deadline_days)), 2) if remaining > 0 else 0.0
    deadline_summary = (
        f"Over {int(deadline_days)} day(s): up to {format_inr(cuts_available)} from non-essential cuts "
        f"({round(deadline_factor * 100)}% of {format_inr(monthly_cuts)}/month)"
        + (f" · Need {format_inr(daily_target)}/day for shortfall." if remaining > 0 else " · Fully covered within deadline.")
    )

    return {
        "requested_amount": round(float(amount), 2),
        "deadline_days": int(deadline_days),
        "deadline_summary": deadline_summary,
        "daily_shortfall_target": daily_target,
        "sources_in_order": [
            {"source": "Emergency Pot", "available": pot, "allocated": use_pot},
            {
                "source": "My Savings Above 1 Month of Essentials",
                "available": above_one_month,
                "allocated": use_savings,
            },
            {
                "source": f"Non-Essential Cuts ({int(deadline_days)}d prorated)",
                "available": cuts_available,
                "allocated": use_cuts,
            },
        ],
        "total_covered": round(use_pot + use_savings + use_cuts, 2),
        "remaining_shortfall": remaining,
        "neutral_next_steps": [
            "Talk to family or trusted relatives for temporary interest-free support.",
            "Ask your employer for a salary advance or emergency payroll adjustment.",
            "Check active health, travel, or personal insurance policies for reimbursable claims.",
        ],
        "disclaimer": SAFETY_DISCLAIMER,
    }


def _linear_points(value: float, low_x: float, high_x: float, max_pts: int, invert: bool = False) -> float:
    if invert:
        # High value = low risk (e.g., runway)
        if value >= high_x:
            return 0.0
        if value < low_x:
            return float(max_pts)
        ratio = (high_x - value) / max(1e-9, high_x - low_x)
        return round(ratio * max_pts, 2)
    if value <= low_x:
        return 0.0
    if value >= high_x:
        return float(max_pts)
    ratio = (value - low_x) / max(1e-9, high_x - low_x)
    return round(ratio * max_pts, 2)


def _risk_level_for_score(score: int) -> str:
    for lo, hi, label in RISK_LEVELS:
        if lo <= score <= hi:
            return label
    return "Critical"


def _validate_safety_ai_explanation(
    ai_text: str, risk_level: str, allowed_numbers: set[float]
) -> bool:
    if not ai_text:
        return False
    lower = ai_text.lower()
    if risk_level in {"High", "Critical"} and any(
        p in lower for p in ("low risk", "no risk", "completely safe", "nothing to worry")
    ):
        return False
    if risk_level == "Low" and "critical risk" in lower:
        return False
    for m in re.finditer(r"₹\s*([\d,]+(?:\.\d{1,2})?)", ai_text):
        try:
            num = float(m.group(1).replace(",", ""))
        except ValueError:
            return False
        if not any(abs(num - a) < 1.0 for a in allowed_numbers):
            return False
    return True


def compute_risk_score(
    db: Session,
    user: User,
    settings: SafetySettings,
    forecast: dict[str, Any] | None = None,
    today: date | None = None,
    save_snapshot: bool = True,
) -> dict[str, Any]:
    today = today or date.today()
    incomplete, missing = check_safety_profile_completeness(db, user)
    if incomplete:
        return {
            "status": "NEED_MORE_INFO",
            "missing_fields": missing,
            "score": None,
            "level": None,
            "factors": [],
            "how_to_lower_risk": [],
            "explanation": (
                "Please fill in your monthly income, fixed expenses, and savings in your profile "
                f"before PayPilot can compute your Financial Risk Score. {SAFETY_DISCLAIMER}"
            ),
            "disclaimer": SAFETY_DISCLAIMER,
        }

    rf = compute_runway_and_fund(db, user, settings, today)
    if forecast is None:
        forecast = compute_monthly_forecast(
            db, user, today=today, my_cash=rf["my_cash"], monthly_essentials=rf["monthly_essentials"]
        )

    income = float(user.monthly_income or 0.0)
    fixed = float(user.fixed_expenses or 0.0)
    budget = float(user.monthly_budget or 0.0)

    # Monthly spend history for last 3 completed months + current month
    m_totals: list[float] = []
    for delta in (-3, -2, -1):
        yy, mm = _shift_month(today.year, today.month, delta)
        s_d, e_d = _month_range(yy, mm)
        rows_m = (
            db.query(Transaction)
            .filter(
                Transaction.user_id == user.id,
                EXPENSE_FILTER,
                Transaction.transaction_date >= s_d,
                Transaction.transaction_date <= e_d,
            )
            .all()
        )
        m_totals.append(round(sum(effective_user_expense(t) for t in rows_m), 2))
    avg_spend_3m = round(sum(m_totals) / 3.0, 2)

    # 1. Runway (30 pts)
    r_lo, r_hi = RISK_THRESHOLDS["runway_months"]
    pts_runway = _linear_points(rf["runway_months"], r_lo, r_hi, RISK_WEIGHTS["runway"], invert=True)

    # 2. Average spend / income (25 pts)
    si_ratio = (avg_spend_3m / income) if income > 0 else 1.0
    s_lo, s_hi = RISK_THRESHOLDS["spend_to_income_ratio"]
    pts_spend_inc = _linear_points(si_ratio, s_lo, s_hi, RISK_WEIGHTS["spend_to_income"])

    # 3. Projected month-end spend vs budget (15 pts)
    proj_me = float(forecast["month_end"]["expected"])
    pb_ratio = (proj_me / budget) if budget > 0 else 1.0
    b_lo, b_hi = RISK_THRESHOLDS["projected_budget_ratio"]
    pts_proj_budget = _linear_points(pb_ratio, b_lo, b_hi, RISK_WEIGHTS["projected_vs_budget"])

    # 4. Fixed expenses / income (10 pts)
    fi_ratio = (fixed / income) if income > 0 else 1.0
    f_lo, f_hi = RISK_THRESHOLDS["fixed_to_income_ratio"]
    pts_fixed = _linear_points(fi_ratio, f_lo, f_hi, RISK_WEIGHTS["fixed_to_income"])

    # 5. Upcoming bills / available cash (10 pts)
    bills = _upcoming_bills_list(db, user.id, rf["essential_categories"], today)
    upcoming_bills_amt = round(sum(b["amount"] for b in bills), 2)
    bc_ratio = (upcoming_bills_amt / rf["my_cash"]) if rf["my_cash"] > 0 else (1.0 if upcoming_bills_amt > 0 else 0.0)
    u_lo, u_hi = RISK_THRESHOLDS["bills_to_cash_ratio"]
    pts_bills = _linear_points(bc_ratio, u_lo, u_hi, RISK_WEIGHTS["upcoming_bills_to_cash"])

    # 6. Rising 3 months in a row (5 pts)
    trend_rising = m_totals[0] > 0 and m_totals[0] < m_totals[1] < m_totals[2]
    pts_trend = float(RISK_WEIGHTS["spending_trend_3m"]) if trend_rising else 0.0

    # 7. Unusual large spend this month via z-score >= 2.0 (5 pts)
    start_m, _ = _month_range(today.year, today.month)
    hist_90 = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user.id,
            EXPENSE_FILTER,
            Transaction.transaction_date >= today - timedelta(days=90),
            Transaction.transaction_date < start_m,
        )
        .all()
    )
    hist_amts = [effective_user_expense(t) for t in hist_90 if effective_user_expense(t) > 0]
    cur_rows = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user.id,
            EXPENSE_FILTER,
            Transaction.transaction_date >= start_m,
            Transaction.transaction_date <= today,
        )
        .all()
    )
    unusual_amt: float | None = None
    if len(hist_amts) >= 5:
        mean_h = float(np.mean(hist_amts))
        std_h = float(np.std(hist_amts))
        if std_h > 0:
            for t in cur_rows:
                a = effective_user_expense(t)
                if a > 0 and ((a - mean_h) / std_h) >= float(RISK_THRESHOLDS["anomaly_zscore"]):
                    unusual_amt = max(unusual_amt or 0.0, a)
    pts_unusual = float(RISK_WEIGHTS["unusual_large_spend"]) if unusual_amt is not None else 0.0

    factors = [
        {
            "key": "runway",
            "label": "Emergency Runway",
            "points": round(pts_runway, 2),
            "max_points": RISK_WEIGHTS["runway"],
            "reason": f"Your savings cover only {rf['runway_months']:.1f} months of essentials."
            if rf["runway_months"] < 6.0
            else f"Your savings cover {rf['runway_months']:.1f} months of essentials.",
        },
        {
            "key": "spend_to_income",
            "label": "Spending vs Income (3M Avg)",
            "points": round(pts_spend_inc, 2),
            "max_points": RISK_WEIGHTS["spend_to_income"],
            "reason": f"Average spending is {round(si_ratio * 100)}% of your {format_inr(income)} income.",
        },
        {
            "key": "projected_vs_budget",
            "label": "Projected Spend vs Budget",
            "points": round(pts_proj_budget, 2),
            "max_points": RISK_WEIGHTS["projected_vs_budget"],
            "reason": (
                f"Projected month-end spend ({format_inr(proj_me)}) vs {format_inr(budget)} budget."
                if budget > 0
                else "No monthly budget set; cannot verify month-end headroom."
            ),
        },
        {
            "key": "fixed_to_income",
            "label": "Fixed Commitments vs Income",
            "points": round(pts_fixed, 2),
            "max_points": RISK_WEIGHTS["fixed_to_income"],
            "reason": f"Fixed expenses take {round(fi_ratio * 100)}% of monthly income.",
        },
        {
            "key": "upcoming_bills_to_cash",
            "label": "Upcoming Bills vs Available Cash",
            "points": round(pts_bills, 2),
            "max_points": RISK_WEIGHTS["upcoming_bills_to_cash"],
            "reason": f"Upcoming bills ({format_inr(upcoming_bills_amt)}) are {round(bc_ratio * 100)}% of your cash.",
        },
        {
            "key": "spending_trend_3m",
            "label": "3-Month Spending Trend",
            "points": round(pts_trend, 2),
            "max_points": RISK_WEIGHTS["spending_trend_3m"],
            "reason": "Monthly spending rose for 3 consecutive months."
            if trend_rising
            else "Spending has not risen for 3 consecutive months.",
        },
        {
            "key": "unusual_large_spend",
            "label": "Unusual Large Spend",
            "points": round(pts_unusual, 2),
            "max_points": RISK_WEIGHTS["unusual_large_spend"],
            "reason": f"Detected an unusual spend of {format_inr(unusual_amt)} this month."
            if unusual_amt is not None
            else "No unusual large spends detected this month.",
        },
    ]

    total_score = int(round(min(100.0, max(0.0, sum(f["points"] for f in factors)))))
    level = _risk_level_for_score(total_score)

    action_map = {
        "runway": f"Build your emergency pot toward {format_inr(rf['emergency_fund_target'])} to reach 6 months of runway.",
        "spend_to_income": "Trim discretionary spending to keep 3-month average spending at or below 60% of income.",
        "projected_vs_budget": "Slow down non-essential purchases this month to stay within your monthly budget.",
        "fixed_to_income": "Review recurring fixed commitments to bring fixed costs below 40% of income.",
        "upcoming_bills_to_cash": "Keep enough cash above upcoming bills before discretionary spending.",
        "spending_trend_3m": "Pause rising category spends to break the 3-month upward trend.",
        "unusual_large_spend": "Review large one-off transactions and offset them from non-essential categories.",
    }
    how_to_lower = sorted(
        [
            {
                "factor": f["label"],
                "points_gainable": round(f["points"], 2),
                "action": action_map[f["key"]],
            }
            for f in factors
            if f["points"] > 0
        ],
        key=lambda x: x["points_gainable"],
        reverse=True,
    )

    if save_snapshot:
        snap = (
            db.query(RiskSnapshot)
            .filter(RiskSnapshot.user_id == user.id, RiskSnapshot.snapshot_date == today)
            .first()
        )
        if snap is None:
            snap = RiskSnapshot(
                user_id=user.id,
                snapshot_date=today,
                score=total_score,
                level=level,
                runway_months=rf["runway_months"],
                factors_json=factors,
            )
            db.add(snap)
        else:
            snap.score = total_score
            snap.level = level
            snap.runway_months = rf["runway_months"]
            snap.factors_json = factors
        db.commit()

    explanation = (
        f"Your Financial Risk Score is {total_score}/100 ({level}). "
        f"Your savings cover {rf['runway_months']:.1f} months of essentials ({format_inr(rf['monthly_essentials'])}/month). "
        f"{SAFETY_DISCLAIMER}"
    )
    if ai_client.is_configured():
        allowed = {
            float(total_score),
            rf["runway_months"],
            rf["monthly_essentials"],
            rf["available_savings"],
            income,
            proj_me,
            budget,
            upcoming_bills_amt,
        }
        ai_txt = ai_client.call_text(
            "Explain this PayPilot Financial Risk Score in 2-3 friendly sentences. "
            "Use ONLY the provided numbers and INR (₹). Do NOT invent any rupee amount or contradict the risk level.",
            f"Score: {total_score}/100 ({level}), Runway: {rf['runway_months']} months, Factors: {factors}",
            max_tokens=150,
        )
        if ai_txt and _validate_safety_ai_explanation(ai_txt, level, allowed):
            clean = ai_txt.strip()
            if SAFETY_DISCLAIMER not in clean:
                clean = f"{clean} {SAFETY_DISCLAIMER}"
            explanation = clean

    return {
        "status": "OK",
        "score": total_score,
        "level": level,
        "factors": factors,
        "how_to_lower_risk": how_to_lower,
        "unusual_large_spend": unusual_amt,
        "explanation": explanation,
        "disclaimer": SAFETY_DISCLAIMER,
    }


def evaluate_and_create_alerts(
    db: Session,
    user: User,
    rf: dict[str, Any],
    risk: dict[str, Any],
    forecast: dict[str, Any],
    today: date | None = None,
) -> list[dict[str, Any]]:
    today = today or date.today()
    if risk.get("status") != "OK":
        return []

    candidates: list[tuple[str, str, str, str]] = []
    budget = float(user.monthly_budget or 0.0)
    proj_me = float(forecast["month_end"]["expected"])

    if budget > 0 and proj_me > budget:
        candidates.append((
            "projected_overspend",
            "high",
            "Projected Month-End Overspend",
            f"Projected spend of {format_inr(proj_me)} exceeds your {format_inr(budget)} budget.",
        ))

    d_low = forecast.get("days_to_low_balance")
    if d_low is not None and d_low <= ALERT_LOW_BALANCE_DAYS:
        candidates.append((
            "low_balance_14d",
            "critical" if d_low <= 5 else "high",
            "Low Cash Warning Within 14 Days",
            f"Available cash may drop below 1 month of essentials by {forecast.get('low_balance_date')}.",
        ))

    prev_snap = (
        db.query(RiskSnapshot)
        .filter(RiskSnapshot.user_id == user.id, RiskSnapshot.snapshot_date < today)
        .order_by(RiskSnapshot.snapshot_date.desc())
        .first()
    )
    order = {"Low": 0, "Moderate": 1, "High": 2, "Critical": 3}
    if prev_snap and order.get(risk["level"], 0) > order.get(prev_snap.level, 0):
        candidates.append((
            "risk_worsened",
            "high",
            "Financial Risk Level Increased",
            f"Risk level moved from {prev_snap.level} to {risk['level']} ({risk['score']}/100).",
        ))

    if rf["runway_months"] < ALERT_RUNWAY_MONTHS:
        candidates.append((
            "runway_under_3m",
            "high",
            "Emergency Runway Under 3 Months",
            f"Current savings cover {rf['runway_months']:.1f} months of essentials (below 3.0 months).",
        ))

    if rf["emergency_fund_target"] > 0 and rf["emergency_fund_progress_pct"] < ALERT_FUND_PROGRESS_PCT:
        candidates.append((
            "fund_below_50pct",
            "moderate",
            "Emergency Fund Below 50% of Target",
            f"Emergency fund is at {rf['emergency_fund_progress_pct']}% of your {format_inr(rf['emergency_fund_target'])} target.",
        ))

    if risk.get("unusual_large_spend"):
        candidates.append((
            "unusual_spend",
            "moderate",
            "Large Unusual Spend Detected",
            f"Detected an unusually large spend of {format_inr(risk['unusual_large_spend'])} this month.",
        ))

    created_ids: list[int] = []
    for key, sev, title, msg in candidates:
        exists = (
            db.query(SafetyAlert.id)
            .filter(
                SafetyAlert.user_id == user.id,
                SafetyAlert.trigger_key == key,
                SafetyAlert.alert_date == today,
            )
            .first()
        )
        if not exists:
            al = SafetyAlert(
                user_id=user.id,
                trigger_key=key,
                alert_date=today,
                severity=sev,
                title=title,
                message=msg,
                is_read=False,
            )
            db.add(al)
            db.flush()
            created_ids.append(al.id)
    if created_ids:
        db.commit()

    rows = (
        db.query(SafetyAlert)
        .filter(SafetyAlert.user_id == user.id)
        .order_by(SafetyAlert.alert_date.desc(), SafetyAlert.id.desc())
        .limit(30)
        .all()
    )
    return [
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
    ]

