"""
Monthly Spending Prediction & Rolling-Origin Backtest for PayPilot Safety Center.

Compares multiple forecasting models per user using rolling-origin cross-validation:
  - run_rate: current-month / recent daily pace
  - three_month_avg: 3-month rolling mean
  - ridge: Ridge regression on lag + calendar seasonality features
  - holt_winters: Exponential smoothing (only with 12+ months of history)
  - gbr: GradientBoostingRegressor (only with 8+ months of history)

Selects the model with the lowest MAE, builds an 80% interval (10th/90th
percentile of backtest residuals), and handles cold-start (< 2 months) cleanly.
"""

from __future__ import annotations

import calendar
import math
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

import numpy as np
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import Ridge
from sqlalchemy.orm import Session

from ai_analytics import EXPENSE_FILTER, _month_range, _shift_month
from models import Transaction, User
from modules.friend_ledger import effective_user_expense
from modules.safety_config import SAFETY_DISCLAIMER

try:
    from statsmodels.tsa.holtwinters import ExponentialSmoothing  # type: ignore

    HAS_STATSMODELS = True
except Exception:
    HAS_STATSMODELS = False


def _user_expense_rows(db: Session, user_id: int, up_to: date) -> list[Transaction]:
    return (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            EXPENSE_FILTER,
            Transaction.transaction_date <= up_to,
        )
        .order_by(Transaction.transaction_date.asc(), Transaction.id.asc())
        .all()
    )


def build_monthly_series(
    rows: list[Transaction], today: date
) -> tuple[list[tuple[int, int]], list[float], dict[tuple[int, int], dict[str, float]]]:
    """Return ordered (year, month) keys, monthly totals, and per-category monthly totals."""
    if not rows:
        return [], [], {}

    monthly_totals: dict[tuple[int, int], float] = defaultdict(float)
    cat_totals: dict[tuple[int, int], dict[str, float]] = defaultdict(lambda: defaultdict(float))
    min_d = rows[0].transaction_date
    for t in rows:
        amt = effective_user_expense(t)
        if amt <= 0:
            continue
        ym = (t.transaction_date.year, t.transaction_date.month)
        monthly_totals[ym] += amt
        cat = t.category or "Other"
        cat_totals[ym][cat] += amt

    # Build contiguous completed months strictly before today's month
    cur_ym = (today.year, today.month)
    y, m = min_d.year, min_d.month
    keys: list[tuple[int, int]] = []
    vals: list[float] = []
    while (y, m) < cur_ym:
        keys.append((y, m))
        vals.append(round(monthly_totals.get((y, m), 0.0), 2))
        y, m = _shift_month(y, m, 1)
    return keys, vals, cat_totals


def _predict_run_rate(history: list[float]) -> float:
    return float(history[-1]) if history else 0.0


def _predict_3m_avg(history: list[float]) -> float:
    window = history[-3:]
    return float(sum(window) / len(window)) if window else 0.0


def _featurize(history: list[float], keys: list[tuple[int, int]]) -> tuple[np.ndarray, np.ndarray]:
    X, y = [], []
    for i in range(3, len(history)):
        _, month = keys[i]
        angle = 2.0 * math.pi * (month / 12.0)
        X.append([
            history[i - 1],
            history[i - 2],
            history[i - 3],
            math.sin(angle),
            math.cos(angle),
        ])
        y.append(history[i])
    return np.asarray(X, dtype=float), np.asarray(y, dtype=float)


def _predict_ridge(history: list[float], keys: list[tuple[int, int]], target_ym: tuple[int, int]) -> float:
    if len(history) < 4:
        return _predict_3m_avg(history)
    X, y = _featurize(history, keys)
    model = Ridge(alpha=1.0)
    model.fit(X, y)
    angle = 2.0 * math.pi * (target_ym[1] / 12.0)
    x_next = np.array([[history[-1], history[-2], history[-3], math.sin(angle), math.cos(angle)]])
    return float(max(0.0, model.predict(x_next)[0]))


def _predict_gbr(history: list[float], keys: list[tuple[int, int]], target_ym: tuple[int, int]) -> float:
    if len(history) < 8:
        return _predict_3m_avg(history)
    X, y = _featurize(history, keys)
    model = GradientBoostingRegressor(n_estimators=40, max_depth=2, learning_rate=0.1, random_state=42)
    model.fit(X, y)
    angle = 2.0 * math.pi * (target_ym[1] / 12.0)
    x_next = np.array([[history[-1], history[-2], history[-3], math.sin(angle), math.cos(angle)]])
    return float(max(0.0, model.predict(x_next)[0]))


def _predict_holt_winters(history: list[float]) -> float:
    if len(history) < 12:
        return _predict_3m_avg(history)
    if HAS_STATSMODELS:
        try:
            fit = ExponentialSmoothing(
                np.asarray(history, dtype=float),
                trend="add",
                seasonal="add",
                seasonal_periods=12,
            ).fit(optimized=True)
            return float(max(0.0, fit.forecast(1)[0]))
        except Exception:
            pass
    # Pure-numpy damped exponential smoothing fallback
    alpha, beta = 0.4, 0.2
    level = history[0]
    trend = history[1] - history[0]
    for val in history[1:]:
        prev_level = level
        level = alpha * val + (1 - alpha) * (level + trend)
        trend = beta * (level - prev_level) + (1 - beta) * trend
    return float(max(0.0, level + trend))


def backtest_models(
    keys: list[tuple[int, int]], values: list[float]
) -> tuple[str, dict[str, dict[str, Any]], list[float]]:
    """
    Rolling-origin backtest across candidate models.
    Returns (best_model_name, metrics_by_model, residuals_of_best).
    """
    n = len(values)
    candidates: dict[str, Any] = {
        "run_rate": lambda h, k, ym: _predict_run_rate(h),
        "three_month_avg": lambda h, k, ym: _predict_3m_avg(h),
        "ridge": _predict_ridge,
    }
    if n >= 8:
        candidates["gradient_boosting"] = _predict_gbr
    if n >= 12:
        candidates["holt_winters"] = lambda h, k, ym: _predict_holt_winters(h)

    min_train = 3 if n >= 4 else 1
    metrics: dict[str, dict[str, Any]] = {}
    residuals_map: dict[str, list[float]] = {}

    for name, fn in candidates.items():
        errs: list[float] = []
        abs_errs: list[float] = []
        pct_errs: list[float] = []
        for idx in range(min_train, n):
            pred = fn(values[:idx], keys[:idx], keys[idx])
            actual = values[idx]
            err = actual - pred
            errs.append(err)
            abs_errs.append(abs(err))
            if actual > 0:
                pct_errs.append(abs(err) / actual * 100.0)
        mae = float(np.mean(abs_errs)) if abs_errs else 0.0
        mape = float(np.mean(pct_errs)) if pct_errs else 0.0
        metrics[name] = {
            "model": name,
            "mae": round(mae, 2),
            "mape": round(mape, 2),
            "samples": len(abs_errs),
        }
        residuals_map[name] = errs

    best_name = min(metrics.keys(), key=lambda m: metrics[m]["mae"])
    return best_name, metrics, residuals_map.get(best_name, [])


def _day_of_week_weights(rows: list[Transaction], today: date) -> dict[int, float]:
    """Compute relative spending weight per weekday (0=Mon..6=Sun) plus salary-day boost."""
    cutoff = today - timedelta(days=90)
    by_dow: dict[int, float] = defaultdict(float)
    cnt_dow: dict[int, int] = defaultdict(int)
    for t in rows:
        if t.transaction_date < cutoff:
            continue
        amt = effective_user_expense(t)
        if amt <= 0:
            continue
        d = t.transaction_date.weekday()
        by_dow[d] += amt
        cnt_dow[d] += 1
    avg_per_dow = {d: (by_dow[d] / max(1, cnt_dow[d])) for d in range(7)}
    mean_all = sum(avg_per_dow.values()) / 7.0
    if mean_all <= 0:
        return {d: 1.0 for d in range(7)}
    return {d: max(0.5, min(2.0, avg_per_dow[d] / mean_all)) for d in range(7)}


def _unpaid_recurring_this_month(rows: list[Transaction], today: date) -> float:
    start_m, _ = _month_range(today.year, today.month)
    prev_end = start_m - timedelta(days=1)
    prev_start = date(prev_end.year, prev_end.month, 1)

    prev_rec = [
        t for t in rows
        if t.is_recurring and prev_start <= t.transaction_date <= prev_end
    ]
    if not prev_rec:
        return 0.0
    paid_merchants = {
        (t.merchant or "").strip().lower()
        for t in rows
        if start_m <= t.transaction_date <= today
    }
    return round(
        sum(
            effective_user_expense(t)
            for t in prev_rec
            if (t.merchant or "").strip().lower() not in paid_merchants
        ),
        2,
    )


def _interval_from_residuals(
    expected: float, residuals: list[float], cold_start: bool
) -> tuple[float, float]:
    expected = max(0.0, float(expected))
    if cold_start or len(residuals) < 2:
        # Wider 80% band under cold start
        low = round(max(0.0, expected * 0.70), 2)
        high = round(max(low, expected * 1.35), 2)
        return low, high
    q10 = float(np.percentile(residuals, 10))
    q90 = float(np.percentile(residuals, 90))
    low = round(max(0.0, expected + min(0.0, q10)), 2)
    high = round(max(expected, expected + max(0.0, q90)), 2)
    if high <= low:
        low = round(max(0.0, expected * 0.85), 2)
        high = round(max(expected, expected * 1.15), 2)
    return low, high


def compute_monthly_forecast(
    db: Session,
    user: User,
    today: date | None = None,
    my_cash: float = 0.0,
    monthly_essentials: float = 0.0,
) -> dict[str, Any]:
    today = today or date.today()
    rows = _user_expense_rows(db, user.id, today)
    keys, hist_vals, cat_hist = build_monthly_series(rows, today)

    start_m, end_m = _month_range(today.year, today.month)
    days_in_month = end_m.day
    spent_so_far = round(
        sum(effective_user_expense(t) for t in rows if start_m <= t.transaction_date <= today),
        2,
    )
    elapsed_days = max(1, today.day)
    remaining_days = max(0, days_in_month - today.day)
    run_rate_month = round((spent_so_far / elapsed_days) * days_in_month, 2)

    cold_start = len(hist_vals) < 2
    if cold_start:
        best_model = "run_rate"
        mae = 0.0
        mape = 0.0
        comparison = [{"model": "run_rate", "mae": 0.0, "mape": 0.0, "samples": 0}]
        residuals: list[float] = []
        base_month_pred = run_rate_month
        confidence_note = "Low confidence: not enough history"
    else:
        best_model, metrics_map, residuals = backtest_models(keys, hist_vals)
        comparison = sorted(metrics_map.values(), key=lambda x: x["mae"])
        mae = metrics_map[best_model]["mae"]
        mape = metrics_map[best_model]["mape"]
        cur_ym = (today.year, today.month)
        if best_model == "run_rate":
            base_month_pred = run_rate_month if spent_so_far > 0 else _predict_run_rate(hist_vals)
        elif best_model == "three_month_avg":
            base_month_pred = _predict_3m_avg(hist_vals)
        elif best_model == "ridge":
            base_month_pred = _predict_ridge(hist_vals, keys, cur_ym)
        elif best_model == "gradient_boosting":
            base_month_pred = _predict_gbr(hist_vals, keys, cur_ym)
        else:
            base_month_pred = _predict_holt_winters(hist_vals)
        confidence_note = f"Selected {best_model} via rolling-origin backtest (lowest MAE)."

    # Remaining spend incorporates day-of-week pattern, salary-day effect (days 1-5), and unpaid recurring bills
    dow_weights = _day_of_week_weights(rows, today)
    unpaid_bills = _unpaid_recurring_this_month(rows, today)
    base_daily = max(0.0, (base_month_pred - unpaid_bills) / max(1, days_in_month))
    expected_rem_variable = 0.0
    for offset in range(1, remaining_days + 1):
        d = today + timedelta(days=offset)
        salary_mult = 1.15 if d.day <= 5 else 1.0
        expected_rem_variable += base_daily * dow_weights[d.weekday()] * salary_mult

    month_end_expected = round(max(spent_so_far, spent_so_far + expected_rem_variable + unpaid_bills), 2)
    rem_scale = (remaining_days / max(1, days_in_month)) if not cold_start else 1.0
    scaled_residuals = [r * max(0.35, rem_scale) for r in residuals]
    me_low, me_high = _interval_from_residuals(month_end_expected, scaled_residuals, cold_start)
    me_low = round(max(spent_so_far, me_low), 2)
    me_high = round(max(month_end_expected, me_high), 2)

    # Next 4 weeks & Next month
    next_month_ym = _shift_month(today.year, today.month, 1)
    if cold_start:
        next_month_exp = run_rate_month
    else:
        ext_hist = hist_vals + [month_end_expected]
        ext_keys = keys + [(today.year, today.month)]
        if best_model == "ridge":
            next_month_exp = _predict_ridge(ext_hist, ext_keys, next_month_ym)
        elif best_model == "gradient_boosting":
            next_month_exp = _predict_gbr(ext_hist, ext_keys, next_month_ym)
        elif best_model == "holt_winters":
            next_month_exp = _predict_holt_winters(ext_hist)
        elif best_model == "three_month_avg":
            next_month_exp = _predict_3m_avg(ext_hist)
        else:
            next_month_exp = month_end_expected
    next_month_exp = round(max(0.0, next_month_exp), 2)
    nm_low, nm_high = _interval_from_residuals(next_month_exp, residuals, cold_start)

    w4_exp = round(next_month_exp * (28.0 / 30.0), 2)
    w4_low, w4_high = _interval_from_residuals(w4_exp, [r * (28.0 / 30.0) for r in residuals], cold_start)

    # Per-category forecast
    cur_cat_spent: dict[str, float] = defaultdict(float)
    for t in rows:
        if start_m <= t.transaction_date <= today:
            amt = effective_user_expense(t)
            if amt > 0:
                cur_cat_spent[t.category or "Other"] += amt
    all_cats = set(cur_cat_spent.keys())
    for ym in keys[-3:]:
        all_cats.update(cat_hist.get(ym, {}).keys())

    cat_forecasts: list[dict[str, Any]] = []
    for cat in sorted(all_cats):
        hist_c = [cat_hist.get(ym, {}).get(cat, 0.0) for ym in keys[-3:]]
        avg_c = (sum(hist_c) / len(hist_c)) if hist_c else 0.0
        spent_c = round(cur_cat_spent.get(cat, 0.0), 2)
        exp_c = round(max(spent_c, spent_c + (avg_c * remaining_days / max(1, days_in_month)) if avg_c > 0 else (spent_c / elapsed_days) * days_in_month), 2)
        c_low = round(max(spent_c, exp_c * 0.8), 2)
        c_high = round(max(exp_c, exp_c * 1.25), 2)
        cat_forecasts.append({
            "category": cat,
            "spent_so_far": spent_c,
            "low": c_low,
            "expected": exp_c,
            "high": c_high,
        })
    cat_forecasts.sort(key=lambda x: x["expected"], reverse=True)

    # Probability of exceeding monthly budget
    budget = float(user.monthly_budget or 0.0)
    prob_exceed = 0.0
    if budget > 0:
        spread = max(1.0, (me_high - me_low) / 2.56)
        z = (month_end_expected - budget) / spread
        prob_exceed = round(min(0.99, max(0.01, 0.5 * (1.0 + math.erf(z / math.sqrt(2.0))))), 2)

    # Projected date when balance drops below safe level (1 month of essentials)
    safe_floor = max(0.0, monthly_essentials)
    daily_burn = max(0.0, (month_end_expected - spent_so_far) / max(1, remaining_days)) if remaining_days > 0 else (month_end_expected / max(1, days_in_month))
    monthly_income = float(user.monthly_income or 0.0)
    low_balance_date: str | None = None
    days_to_low_balance: int | None = None
    sim_cash = float(my_cash)
    for d_off in range(0, 91):
        sim_d = today + timedelta(days=d_off)
        if d_off > 0:
            if sim_d.day == 1 and monthly_income > 0:
                sim_cash += monthly_income
            sim_cash -= daily_burn
        if sim_cash < safe_floor:
            low_balance_date = sim_d.isoformat()
            days_to_low_balance = d_off
            break

    return {
        "month": f"{today.year:04d}-{today.month:02d}",
        "spent_so_far": spent_so_far,
        "unpaid_recurring_bills": unpaid_bills,
        "month_end": {"low": me_low, "expected": month_end_expected, "high": me_high},
        "next_4_weeks": {"low": w4_low, "expected": w4_exp, "high": w4_high},
        "next_month": {"low": nm_low, "expected": next_month_exp, "high": nm_high},
        "categories": cat_forecasts,
        "monthly_budget": budget,
        "budget_exceed_probability": prob_exceed,
        "safe_balance_floor": round(safe_floor, 2),
        "low_balance_date": low_balance_date,
        "days_to_low_balance": days_to_low_balance,
        "model_used": best_model,
        "mae": mae,
        "mape": mape,
        "low_confidence": cold_start,
        "confidence_note": confidence_note,
        "model_comparison": comparison,
        "disclaimer": SAFETY_DISCLAIMER,
    }

