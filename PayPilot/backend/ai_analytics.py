import calendar
import re
from datetime import date, timedelta

from sqlalchemy import or_
from sqlalchemy.orm import Session

from models import (
    ChatHistory,
    HabitScoreRecord,
    PredictionRecord,
    SavingsTipRecord,
    Transaction,
    User,
)
from modules.ai_client import ai_client
from modules.auto_categorizer import categorize_merchant
from modules.friend_ledger import effective_user_expense

# Shared expense filter: money received (CREDIT) NEVER counts as spending
EXPENSE_FILTER = or_(Transaction.tx_type.is_(None), Transaction.tx_type != "CREDIT")


def _sum_user_expenses(db: Session, user_id: int, start_d: date, end_d: date) -> float:
    rows = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            EXPENSE_FILTER,
            Transaction.transaction_date >= start_d,
            Transaction.transaction_date <= end_d,
        )
        .all()
    )
    return round(sum(effective_user_expense(t) for t in rows), 2)


def _category_user_expenses(
    db: Session, user_id: int, start_d: date, end_d: date
) -> list[tuple[str, float]]:
    rows = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            EXPENSE_FILTER,
            Transaction.transaction_date >= start_d,
            Transaction.transaction_date <= end_d,
        )
        .all()
    )
    totals: dict[str, float] = {}
    for t in rows:
        amt = effective_user_expense(t)
        if amt <= 0:
            continue
        cat = t.category or "Other"
        totals[cat] = totals.get(cat, 0.0) + amt
    return sorted(totals.items(), key=lambda x: x[1], reverse=True)


def format_inr(amount: float, decimals: int = 0) -> str:
    """Format a number in Indian en_IN numbering system (e.g. ₹1,25,000)."""
    neg = amount < 0
    val = abs(float(amount))
    if decimals > 0:
        s = f"{val:.{decimals}f}"
        int_part, dec_part = s.split(".")
    else:
        int_part = str(round(val))
        dec_part = ""

    if len(int_part) > 3:
        last3 = int_part[-3:]
        rest = int_part[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        formatted = ",".join(reversed(groups)) + "," + last3
    else:
        formatted = int_part

    prefix = "-₹" if neg else "₹"
    return f"{prefix}{formatted}.{dec_part}" if dec_part else f"{prefix}{formatted}"


def get_profile_completeness(user: User) -> tuple[bool, list[str]]:
    missing: list[str] = []
    if user.monthly_income is None:
        missing.append("monthly_income")
    if user.fixed_expenses is None:
        missing.append("fixed_expenses")
    if user.emergency_fund is None:
        missing.append("emergency_fund")
    return (len(missing) > 0, missing)


def _month_range(year: int, month: int) -> tuple[date, date]:
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


def _shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    """Exact calendar month arithmetic (never 30-day steps)."""
    total = year * 12 + (month - 1) + delta
    new_year = total // 12
    new_month = (total % 12) + 1
    return new_year, new_month


def compute_health_score(db: Session, user: User, today: date | None = None) -> int:
    today = today or date.today()
    start_m, end_m = _month_range(today.year, today.month)

    month_spend = _sum_user_expenses(db, user.id, start_m, end_m)

    score = 60
    budget = user.monthly_budget or 0.0
    income = user.monthly_income or 0.0

    if budget > 0:
        ratio = month_spend / budget
        if ratio <= 0.7:
            score += 20
        elif ratio <= 0.9:
            score += 10
        elif ratio <= 1.0:
            score += 2
        else:
            score -= min(25, int((ratio - 1.0) * 40))

    if income > 0:
        fixed = user.fixed_expenses or 0.0
        savings_rate = (income - fixed - month_spend) / income
        if savings_rate >= 0.25:
            score += 15
        elif savings_rate >= 0.1:
            score += 8
        elif savings_rate < 0:
            score -= 15

    if (user.emergency_fund or 0.0) >= 50000:
        score += 5

    return max(0, min(100, score))


def compute_prediction(db: Session, user: User, today: date | None = None) -> dict:
    today = today or date.today()
    thirty_days_ago = today - timedelta(days=30)

    total_30d = _sum_user_expenses(db, user.id, thirty_days_ago, today)

    daily_avg = total_30d / 30.0
    days_in_month = calendar.monthrange(today.year, today.month)[1]
    start_m, _ = _month_range(today.year, today.month)

    spent_so_far = _sum_user_expenses(db, user.id, start_m, today)

    remaining_days = max(0, days_in_month - today.day)
    projected_month_end = round(spent_so_far + (daily_avg * remaining_days), 2)
    projected_weekly = round(daily_avg * 7.0, 2)

    budget = user.monthly_budget or 0.0
    if budget > 0:
        ratio = projected_month_end / budget
        if ratio > 1.05:
            risk_level = "High"
            warning = (
                f"At {format_inr(daily_avg)}/day, you may hit {format_inr(projected_month_end)} "
                f"by month-end, exceeding your {format_inr(budget)} budget."
            )
        elif ratio >= 0.85:
            risk_level = "Medium"
            warning = (
                f"Projected month-end spend is {format_inr(projected_month_end)} "
                f"({round(ratio * 100)}% of your {format_inr(budget)} budget). Keep an eye on discretionary spends."
            )
        else:
            risk_level = "Low"
            warning = (
                f"You are on track! Projected month-end spend is {format_inr(projected_month_end)} "
                f"within your {format_inr(budget)} budget."
            )
    else:
        risk_level = "Medium" if daily_avg > 1500 else "Low"
        warning = (
            f"Your 30-day daily average is {format_inr(daily_avg)}. "
            "Set a monthly budget in your profile for accurate overspending alerts."
        )

    rec = PredictionRecord(
        user_id=user.id,
        projected_month_end=projected_month_end,
        projected_weekly=projected_weekly,
        risk_level=risk_level,
        warning_message=warning,
    )
    db.add(rec)
    db.commit()

    return {
        "daily_average": round(daily_avg, 2),
        "spent_this_month": round(spent_so_far, 2),
        "projected_month_end": projected_month_end,
        "projected_weekly": projected_weekly,
        "risk_level": risk_level,
        "warning_message": warning,
        "monthly_budget": budget,
    }


def compute_savings_tips(db: Session, user: User, today: date | None = None) -> dict:
    today = today or date.today()
    start_m, end_m = _month_range(today.year, today.month)

    cat_totals = _category_user_expenses(db, user.id, start_m, end_m)

    tips: list[dict] = []
    rate_map = {
        "Food": (0.15, "Trimming delivery/dining orders in Food by 15%"),
        "Shopping": (0.20, "Pausing impulse Shopping purchases by 20%"),
        "Entertainment": (
            0.25,
            "Reviewing subscriptions & outings in Entertainment by 25%",
        ),
        "Travel": (0.12, "Combining trips or using metro/passes in Travel by 12%"),
        "Bills": (0.08, "Auditing recurring plans in Bills by 8%"),
    }

    for cat, total in cat_totals[:4]:
        if total <= 0:
            continue
        pct, action = rate_map.get(cat, (0.10, f"Trimming {cat} spends by 10%"))
        est = round(total * pct, 0)
        if est >= 50:
            tips.append(
                {
                    "category": cat,
                    "current_spend": round(total, 2),
                    "estimated_saving": est,
                    "tip": f"{action} could save {format_inr(est)} this month.",
                }
            )

    if not tips:
        tips.append(
            {
                "category": "General",
                "current_spend": 0.0,
                "estimated_saving": 1500.0,
                "tip": "Start logging daily UPI & card spends to unlock personalized savings tips.",
            }
        )

    health_score = compute_health_score(db, user, today=today)
    db.add(HabitScoreRecord(user_id=user.id, score=health_score))
    for t in tips[:3]:
        db.add(
            SavingsTipRecord(
                user_id=user.id,
                category=t["category"],
                tip_text=t["tip"],
                estimated_saving=t["estimated_saving"],
            )
        )
    db.commit()

    return {
        "health_score": health_score,
        "total_potential_saving": round(sum(t["estimated_saving"] for t in tips), 2),
        "tips": tips,
    }


def compute_dashboard(db: Session, user: User, today: date | None = None) -> dict:
    today = today or date.today()
    start_m, end_m = _month_range(today.year, today.month)

    this_month_spend = _sum_user_expenses(db, user.id, start_m, end_m)

    budget = float(user.monthly_budget or 0.0)
    remaining = round(budget - this_month_spend, 2) if budget > 0 else 0.0
    budget_used_pct = round((this_month_spend / budget) * 100, 1) if budget > 0 else 0.0

    # Category distribution sorted high -> low
    cat_rows = _category_user_expenses(db, user.id, start_m, end_m)
    category_distribution = [
        {
            "category": cat,
            "amount": round(float(tot), 2),
            "percentage": round((float(tot) / this_month_spend) * 100, 1)
            if this_month_spend > 0
            else 0.0,
        }
        for cat, tot in cat_rows
    ]

    # 6-month trend using exact calendar month arithmetic
    six_month_trend: list[dict] = []
    for delta in range(-5, 1):
        y, m = _shift_month(today.year, today.month, delta)
        ms, me = _month_range(y, m)
        tot = _sum_user_expenses(db, user.id, ms, me)
        six_month_trend.append(
            {
                "month": f"{calendar.month_abbr[m]} {y}",
                "month_key": f"{y:04d}-{m:02d}",
                "amount": round(float(tot), 2),
            }
        )

    latest_txs = (
        db.query(Transaction)
        .filter(Transaction.user_id == user.id)
        .order_by(Transaction.transaction_date.desc(), Transaction.id.desc())
        .limit(5)
        .all()
    )

    health_score = compute_health_score(db, user, today=today)
    incomplete, missing_fields = get_profile_completeness(user)

    insights: list[str] = []
    if incomplete:
        insights.append(
            "Complete your financial profile (income, fixed expenses, emergency fund) for accurate predictions and affordability checks."
        )
    if budget > 0 and budget_used_pct >= 80:
        insights.append(
            f"You have used {budget_used_pct}% of your {format_inr(budget)} monthly budget."
        )
    if category_distribution:
        top = category_distribution[0]
        insights.append(
            f"Top spending category this month is {top['category']} at {format_inr(float(top['amount']))}."
        )
    if not insights:
        insights.append(
            "Log your expenses or sync bank SMS to start seeing personalized insights."
        )

    return {
        "this_month_spending": round(float(this_month_spend), 2),
        "monthly_budget": budget,
        "remaining_balance": remaining,
        "budget_used_percentage": budget_used_pct,
        "category_distribution": category_distribution,
        "six_month_trend": six_month_trend,
        "latest_transactions": [
            {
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
            }
            for t in latest_txs
        ],
        "financial_health_score": health_score,
        "ai_insights": insights,
        "profile_incomplete": incomplete,
        "missing_profile_fields": missing_fields,
    }


def _try_parse_chat_expense(message: str) -> tuple[float, str, str] | None:
    """Parse sentences like 'spent 200 on lunch at Chaayos' or 'paid ₹450 for uber'."""
    text = message.strip()
    pattern = re.search(
        r"\b(?:spent|paid|bought|added|expense)\s+(?:rs\.?|inr|₹)?\s*([\d,]+(?:\.\d{1,2})?)"
        r"(?:\s+(?:on|for|at)\s+(.+))?",
        text,
        re.IGNORECASE,
    )
    if not pattern:
        return None
    amt_str = pattern.group(1).replace(",", "")
    try:
        amount = float(amt_str)
    except ValueError:
        return None
    if amount <= 0:
        return None

    tail = (pattern.group(2) or "General Expense").strip()
    at_match = re.search(r"\bat\s+([A-Za-z0-9 &._'-]+)$", tail, re.IGNORECASE)
    if at_match:
        merchant = at_match.group(1).strip()
        notes = tail
    else:
        merchant = tail
        notes = tail
    return (amount, merchant[:180], notes[:200])


def handle_chat(
    db: Session, user: User, message: str
) -> tuple[str, Transaction | None]:
    db.add(ChatHistory(user_id=user.id, role="user", message=message))
    db.commit()

    added_tx: Transaction | None = None
    parsed = _try_parse_chat_expense(message)

    if parsed:
        amount, merchant, notes = parsed
        cat = categorize_merchant(db, user.id, merchant, amount=amount, tx_type="DEBIT")
        if cat == "Other" and notes != merchant:
            cat = categorize_merchant(
                db, user.id, notes, amount=amount, tx_type="DEBIT"
            )

        added_tx = Transaction(
            user_id=user.id,
            amount=amount,
            category=cat,
            merchant=merchant,
            payment_method="UPI",
            transaction_date=date.today(),
            notes=f"Added via PayPilot AI Chat: {notes}",
            tx_type="DEBIT",
        )
        db.add(added_tx)
        db.commit()
        db.refresh(added_tx)
        reply = (
            f"Saved expense: {format_inr(amount)} at {merchant} under {cat} "
            f"for {added_tx.transaction_date.isoformat()}."
        )
    else:
        dash = compute_dashboard(db, user)
        pred = compute_prediction(db, user)
        tips_data = compute_savings_tips(db, user)
        lower = message.lower()

        if any(k in lower for k in ["how much", "spent", "spending", "total"]):
            reply = (
                f"You have spent {format_inr(dash['this_month_spending'])} this month."
            )
            if dash["monthly_budget"] > 0:
                reply += (
                    f" Your monthly budget is {format_inr(dash['monthly_budget'])} "
                    f"({dash['budget_used_percentage']}% used, {format_inr(dash['remaining_balance'])} remaining)."
                )
        elif any(k in lower for k in ["top category", "highest", "most"]):
            if dash["category_distribution"]:
                top = dash["category_distribution"][0]
                reply = (
                    f"Your top spending category this month is {top['category']} "
                    f"at {format_inr(top['amount'])} ({top['percentage']}% of total spending)."
                )
            else:
                reply = "You have no recorded expenses this month yet."
        elif any(k in lower for k in ["overspend", "predict", "forecast", "risk"]):
            reply = (
                f"Overspending risk: {pred['risk_level']}. "
                f"Projected month-end spend is {format_inr(pred['projected_month_end'])}. "
                f"{pred['warning_message']}"
            )
        elif any(k in lower for k in ["tip", "save", "saving"]):
            first_tip = (
                tips_data["tips"][0]["tip"]
                if tips_data["tips"]
                else "Track daily expenses."
            )
            reply = (
                f"Potential monthly savings: {format_inr(tips_data['total_potential_saving'])}. "
                f"Top tip: {first_tip}"
            )
        elif any(k in lower for k in ["health", "score"]):
            reply = (
                f"Your financial health score is {dash['financial_health_score']}/100."
            )
        else:
            # Check if user asked about a specific category
            matched_cat = next(
                (
                    c
                    for c in dash["category_distribution"]
                    if c["category"].lower() in lower
                ),
                None,
            )
            if matched_cat:
                reply = (
                    f"You have spent {format_inr(matched_cat['amount'])} on "
                    f"{matched_cat['category']} this month ({matched_cat['percentage']}% of spending)."
                )
            elif ai_client.is_configured():
                context = (
                    f"Month spend: {format_inr(dash['this_month_spending'])}, "
                    f"Budget: {format_inr(dash['monthly_budget'])}, "
                    f"Health score: {dash['financial_health_score']}/100, "
                    f"Risk: {pred['risk_level']}."
                )
                ai_reply = ai_client.call_text(
                    "You are PayPilot, a concise Indian personal finance assistant. "
                    "Answer using ONLY the supplied numbers in INR (₹). Do not invent figures.",
                    f"User data: {context}\nUser question: {message}",
                    max_tokens=180,
                )
                reply = ai_reply or (
                    f"This month you spent {format_inr(dash['this_month_spending'])}. "
                    f"Your health score is {dash['financial_health_score']}/100 and overspending risk is {pred['risk_level']}."
                )
            else:
                reply = (
                    f"This month you spent {format_inr(dash['this_month_spending'])}. "
                    f"Health score: {dash['financial_health_score']}/100, risk: {pred['risk_level']}. "
                    'You can also say things like "spent 200 on lunch at Chaayos" to log an expense.'
                )

    db.add(ChatHistory(user_id=user.id, role="assistant", message=reply))
    db.commit()
    return reply, added_tx
