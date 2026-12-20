import math
import re
from datetime import UTC, date, datetime, timedelta

from sqlalchemy.orm import Session

from ai_analytics import EXPENSE_FILTER, format_inr, get_profile_completeness
from models import AffordabilityGoal, AffordabilityReminder, SafetySettings, Transaction, User
from modules.ai_client import ai_client
from modules.friend_ledger import effective_user_expense

DISCLAIMER = "This is a suggestion, not financial advice."


def extract_price_regex(query: str) -> float | None:
    """Extract Indian rupee amounts like ₹40,000, Rs 40k, 1.2 lakh, 1.5L."""
    text = (query or "").strip()

    # Lakh / Lac / L
    lakh_m = re.search(
        r"(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*(?:lakhs?|lacs?|l)\b",
        text,
        re.IGNORECASE,
    )
    if lakh_m:
        return round(float(lakh_m.group(1)) * 100000.0, 2)

    # Crore / Cr
    cr_m = re.search(
        r"(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*(?:crores?|cr)\b", text, re.IGNORECASE
    )
    if cr_m:
        return round(float(cr_m.group(1)) * 10000000.0, 2)

    # Thousands with k (e.g. 40k, 40.5k)
    k_m = re.search(r"(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*k\b", text, re.IGNORECASE)
    if k_m:
        return round(float(k_m.group(1)) * 1000.0, 2)

    # Explicit currency amount (₹40,000 or Rs 40000)
    curr_m = re.search(r"(?:₹|rs\.?|inr)\s*([\d,]+(?:\.\d{1,2})?)", text, re.IGNORECASE)
    if curr_m:
        val = float(curr_m.group(1).replace(",", ""))
        if val > 0:
            return val

    # Fallback standalone number >= 100 (avoid picking '3' from 'in 3 months')
    for num_m in re.finditer(r"\b([\d,]+(?:\.\d{1,2})?)\b", text):
        val = float(num_m.group(1).replace(",", ""))
        if val >= 100:
            return val

    return None


def extract_timing_months(
    query: str, today: date | None = None
) -> tuple[int | None, str]:
    today = today or date.today()
    lower = (query or "").lower()

    if any(p in lower for p in ["right now", "today", "immediately", "now"]):
        return (0, "now")
    if "next month" in lower:
        return (1, "next month")

    m = re.search(r"\bin\s+(\d+)\s+months?\b", lower)
    if m:
        months = max(1, int(m.group(1)))
        return (months, f"in {months} months")

    months_map = {
        "january": 1,
        "jan": 1,
        "february": 2,
        "feb": 2,
        "march": 3,
        "mar": 3,
        "april": 4,
        "apr": 4,
        "may": 5,
        "june": 6,
        "jun": 6,
        "july": 7,
        "jul": 7,
        "august": 8,
        "aug": 8,
        "september": 9,
        "sep": 9,
        "october": 10,
        "oct": 10,
        "november": 11,
        "nov": 11,
        "december": 12,
        "dec": 12,
    }
    by_m = re.search(r"\bby\s+([a-z]+)\b", lower)
    if by_m and by_m.group(1) in months_map:
        target_m = months_map[by_m.group(1)]
        diff = (target_m - today.month) % 12
        if diff == 0:
            diff = 12
        return (diff, f"by {by_m.group(1).title()}")

    return (None, "unspecified")


def _extract_item_name(query: str) -> str:
    cleaned = re.sub(
        r"(?:i\s+want\s+to\s+buy|can\s+i\s+afford|planning\s+to\s+buy|should\s+i\s+buy|buy|a|an|the|for|worth|of)",
        " ",
        query,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"(?:₹|rs\.?|inr)?\s*[\d,]+(?:\.\d+)?\s*(?:k|lakhs?|lacs?|l|crores?|cr)?",
        " ",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\b(?:in\s+\d+\s+months?|next\s+month|by\s+[a-z]+|now|today)\b",
        " ",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .,?!")
    return cleaned.title() if cleaned else "Planned Purchase"


def _compute_avg_monthly_spending(db: Session, user_id: int, today: date) -> float:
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
    total_90d = sum(effective_user_expense(t) for t in rows)
    if total_90d <= 0:
        return 0.0
    return round(float(total_90d) / 3.0, 2)


def _compute_upcoming_bills(db: Session, user_id: int, today: date) -> float:
    """Estimate unpaid recurring bills for the current month."""
    month_start = date(today.year, today.month, 1)
    prev_month_end = month_start - timedelta(days=1)
    prev_month_start = date(prev_month_end.year, prev_month_end.month, 1)

    prev_recurring = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            EXPENSE_FILTER,
            Transaction.is_recurring.is_(True),
            Transaction.transaction_date >= prev_month_start,
            Transaction.transaction_date <= prev_month_end,
        )
        .all()
    )
    if not prev_recurring:
        return 0.0

    paid_merchants = {
        (t.merchant or "").lower()
        for t in db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            EXPENSE_FILTER,
            Transaction.transaction_date >= month_start,
            Transaction.transaction_date <= today,
        )
        .all()
    }
    unpaid = sum(
        t.amount
        for t in prev_recurring
        if (t.merchant or "").lower() not in paid_merchants
    )
    return round(float(unpaid), 2)


def _validate_ai_explanation(
    ai_text: str,
    verdict: str,
    allowed_numbers: set[float],
) -> bool:
    """Discard AI explanation if it invents rupee numbers or contradicts a non-YES verdict."""
    if not ai_text:
        return False

    lower = ai_text.lower()
    if verdict != "YES_NOW":
        forbidden_phrases = [
            "you can afford",
            "go ahead and buy",
            "buy it now",
            "safe to buy now",
        ]
        if any(p in lower for p in forbidden_phrases):
            return False

    # Check every rupee-formatted or large number in AI text against supplied numbers
    for m in re.finditer(r"₹\s*([\d,]+(?:\.\d{1,2})?)", ai_text):
        try:
            num = float(m.group(1).replace(",", ""))
        except ValueError:
            return False
        if not any(abs(num - allowed) < 1.0 for allowed in allowed_numbers):
            return False

    return True


def _build_template_explanation(
    verdict: str,
    item_name: str,
    price: float | None,
    numbers: dict,
    timing_note: str,
) -> str:
    if verdict == "NEED_MORE_INFO":
        if price is None:
            return f"Please include the price of {item_name} (for example, ₹40,000) so PayPilot can check your affordability. {DISCLAIMER}"
        return (
            "Your financial profile is incomplete. Please fill in your monthly income, fixed expenses, "
            f"and current emergency fund/savings before running an affordability check. {DISCLAIMER}"
        )

    safe_price = float(price or 0.0)
    if verdict == "YES_NOW":
        body = (
            f"Yes, you can buy {item_name} for {format_inr(safe_price)} now while keeping your "
            f"{format_inr(numbers['safe_buffer'])} emergency buffer intact. "
            f"After this purchase and {format_inr(numbers['upcoming_bills'])} in upcoming bills, "
            f"you still have {format_inr(numbers['spendable_now'] - safe_price)} in spendable cushion."
        )
    elif verdict == "SAVE_FIRST":
        months = numbers["months_needed"]
        per_month = numbers["monthly_saving_plan"]
        body = (
            f"Hold off on buying {item_name} ({format_inr(safe_price)}) right now so your "
            f"{format_inr(numbers['safe_buffer'])} safety buffer stays protected. "
            f"Saving 70% of your {format_inr(numbers['free_money_per_month'])} monthly free money "
            f"({format_inr(per_month)}/month) gets you there in {months} month(s)."
        )
    else:
        body = (
            f"Buying {item_name} for {format_inr(safe_price)} is not advisable right now because your "
            f"monthly expenses leave {format_inr(numbers['free_money_per_month'])} in free money "
            f"and your {format_inr(numbers['safe_buffer'])} safety buffer must stay protected."
        )

    if timing_note:
        body = f"{body} {timing_note}"
    return f"{body} {DISCLAIMER}"


def evaluate_affordability(db: Session, user: User, query: str) -> dict:
    today = date.today()
    regex_price = extract_price_regex(query)
    timing_months, timing_label = extract_timing_months(query, today=today)
    item_name = _extract_item_name(query)

    if ai_client.is_configured():
        parsed_ai = ai_client.call_json(
            "Extract purchase intent from user text. Return ONLY JSON: "
            '{"item": string, "price": number|null, "timing_months": int|null}.',
            query,
            max_tokens=100,
        )
        if parsed_ai:
            if parsed_ai.get("item"):
                item_name = str(parsed_ai["item"]).strip()[:180] or item_name
            if regex_price is None and parsed_ai.get("price") is not None:
                try:
                    regex_price = float(parsed_ai["price"])
                except (TypeError, ValueError):
                    pass
            if timing_months is None and parsed_ai.get("timing_months") is not None:
                try:
                    timing_months = int(parsed_ai["timing_months"])
                except (TypeError, ValueError):
                    pass

    incomplete, missing = get_profile_completeness(user)
    if regex_price is None or incomplete:
        explanation = _build_template_explanation(
            "NEED_MORE_INFO", item_name, regex_price, {}, ""
        )
        return {
            "verdict": "NEED_MORE_INFO",
            "item_name": item_name,
            "price": regex_price,
            "missing_fields": missing if incomplete else ["price"],
            "numbers": {},
            "explanation": explanation,
            "actions": [],
            "disclaimer": DISCLAIMER,
        }

    income = float(user.monthly_income or 0.0)
    fixed = float(user.fixed_expenses or 0.0)
    safety_row = db.query(SafetySettings).filter(SafetySettings.user_id == user.id).first()
    locked_pot = float(safety_row.emergency_pot_balance or 0.0) if safety_row else 0.0
    savings = round(max(0.0, float(user.emergency_fund or 0.0) - locked_pot), 2)
    avg_spend = _compute_avg_monthly_spending(db, user.id, today)
    upcoming_bills = _compute_upcoming_bills(db, user.id, today)

    free_money = round(income - fixed - avg_spend, 2)
    safe_buffer = round(max(10000.0, 2.0 * (fixed + avg_spend)), 2)
    spendable_now = round(savings - safe_buffer - upcoming_bills, 2)

    months_needed: int | None = None
    monthly_saving_plan = round(max(0.0, free_money * 0.70), 2)
    shortfall = round(max(0.0, regex_price - max(0.0, spendable_now)), 2)

    if (
        regex_price <= spendable_now
        and (savings - regex_price) >= safe_buffer
        and free_money >= 0
    ):
        verdict = "YES_NOW"
        months_needed = 0
    elif free_money <= 0:
        verdict = "NOT_RIGHT_NOW"
    else:
        months_needed = (
            max(1, math.ceil(shortfall / monthly_saving_plan))
            if monthly_saving_plan > 0
            else 99
        )
        verdict = "NOT_RIGHT_NOW" if months_needed > 36 else "SAVE_FIRST"

    timing_note = ""
    if timing_months and timing_months > 0 and verdict != "YES_NOW":
        required_monthly = round(shortfall / timing_months, 2)
        on_track = free_money >= required_monthly > 0
        timing_note = (
            f"For your {timing_label} target, you need {format_inr(required_monthly)}/month "
            f"({'on track' if on_track else 'above your current free money'})."
        )

    numbers = {
        "price": regex_price,
        "monthly_income": income,
        "fixed_costs": fixed,
        "average_spending": avg_spend,
        "free_money_per_month": free_money,
        "current_savings": savings,
        "upcoming_bills": upcoming_bills,
        "safe_buffer": safe_buffer,
        "spendable_now": spendable_now,
        "shortfall": shortfall,
        "months_needed": months_needed,
        "monthly_saving_plan": monthly_saving_plan,
    }

    explanation = _build_template_explanation(
        verdict, item_name, regex_price, numbers, timing_note
    )
    if ai_client.is_configured():
        allowed_nums = {
            float(v) for v in numbers.values() if isinstance(v, (int, float))
        }
        allowed_nums.add(round(max(0.0, spendable_now - regex_price), 2))
        sys_prompt = (
            "Write 3 friendly sentences explaining this affordability verdict for an Indian user. "
            "Use ONLY the provided numbers and INR (₹). Do NOT invent any number. "
            "Do NOT say the user can afford it unless verdict is YES_NOW."
        )
        usr_prompt = f"Item: {item_name}\nVerdict: {verdict}\nNumbers: {numbers}\nTiming: {timing_note}"
        ai_exp = ai_client.call_text(sys_prompt, usr_prompt, max_tokens=180)
        if ai_exp and _validate_ai_explanation(ai_exp, verdict, allowed_nums):
            clean_exp = ai_exp.strip()
            if not clean_exp.endswith(DISCLAIMER):
                clean_exp = f"{clean_exp} {DISCLAIMER}"
            explanation = clean_exp

    return {
        "verdict": verdict,
        "item_name": item_name,
        "price": regex_price,
        "timing": timing_label,
        "numbers": numbers,
        "explanation": explanation,
        "actions": ["Create savings goal", "Remind me later"],
        "disclaimer": DISCLAIMER,
    }


def create_affordability_goal(
    db: Session,
    user_id: int,
    item_name: str,
    target_amount: float,
    target_months: int = 1,
    saved_amount: float = 0.0,
    notes: str | None = None,
) -> AffordabilityGoal:
    goal = AffordabilityGoal(
        user_id=user_id,
        item_name=item_name,
        target_amount=target_amount,
        saved_amount=saved_amount,
        target_months=target_months,
        status="ACTIVE",
        notes=notes,
    )
    db.add(goal)
    db.commit()
    db.refresh(goal)
    return goal


def create_affordability_reminder(
    db: Session,
    user_id: int,
    item_name: str,
    price: float,
    days_from_now: int = 7,
) -> AffordabilityReminder:
    remind_at = datetime.now(UTC).replace(tzinfo=None) + timedelta(days=days_from_now)
    rem = AffordabilityReminder(
        user_id=user_id,
        item_name=item_name,
        price=price,
        remind_at=remind_at,
        status="PENDING",
    )
    db.add(rem)
    db.commit()
    db.refresh(rem)
    return rem
