"""
Centralized thresholds and configuration for PayPilot Safety Center.

All Financial Risk Score weights, thresholds, levels, default essential categories,
and alert triggers live here so they are transparent, auditable, and easy to tune.
"""

from __future__ import annotations

SAFETY_DISCLAIMER = "This is a suggestion based on your PayPilot data, not financial advice."

DEFAULT_TARGET_MONTHS = 6
MIN_TARGET_MONTHS = 3
MAX_TARGET_MONTHS = 12

DEFAULT_ESSENTIAL_CATEGORIES: list[str] = [
    "Bills",
    "Medical",
    "Education",
    "Food",
    "Rent",
    "EMI",
]

WITHDRAWAL_REASONS: tuple[str, ...] = ("Medical", "Job loss", "Urgent travel", "Other")

# Financial Risk Score (0 to 100, higher = riskier). Total max = 100 points.
RISK_WEIGHTS: dict[str, int] = {
    "runway": 30,                  # >= 6.0 months = 0 pts, < 1.0 month = 30 pts (linear between)
    "spend_to_income": 25,         # <= 60% = 0 pts, >= 100% = 25 pts (linear between)
    "projected_vs_budget": 15,     # <= 100% of budget = 0 pts, >= 120% = 15 pts (linear between)
    "fixed_to_income": 10,         # <= 40% = 0 pts, >= 70% = 10 pts (linear between)
    "upcoming_bills_to_cash": 10,  # <= 30% = 0 pts, >= 100% = 10 pts (linear between)
    "spending_trend_3m": 5,        # 5 pts if monthly spending rose for 3 consecutive months
    "unusual_large_spend": 5,      # 5 pts if any this-month spend has z-score >= 2.0
}

RISK_THRESHOLDS: dict[str, tuple[float, float]] = {
    "runway_months": (1.0, 6.0),           # (full_risk_below, zero_risk_at_or_above)
    "spend_to_income_ratio": (0.60, 1.00), # (zero_risk_at_or_below, full_risk_at_or_above)
    "projected_budget_ratio": (1.00, 1.20),
    "fixed_to_income_ratio": (0.40, 0.70),
    "bills_to_cash_ratio": (0.30, 1.00),
    "anomaly_zscore": 2.0,
}

# Levels: 0-24 Low, 25-49 Moderate, 50-74 High, 75-100 Critical
RISK_LEVELS: list[tuple[int, int, str]] = [
    (0, 24, "Low"),
    (25, 49, "Moderate"),
    (50, 74, "High"),
    (75, 100, "Critical"),
]

ALERT_LOW_BALANCE_DAYS = 14
ALERT_RUNWAY_MONTHS = 3.0
ALERT_FUND_PROGRESS_PCT = 50.0

