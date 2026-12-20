"""
Rolling-origin backtest evaluation for PayPilot Monthly Spending Prediction.
Prints a model comparison table (model, MAE, MAPE) and saves a chart for the report.

Usage:
  cd PayPilot/backend
  python -m ml.forecast_eval
"""

from __future__ import annotations

import os
from datetime import date

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from database import SessionLocal
from ml.seed_demo_user import seed_demo_user
from models import User
from modules.safety_forecast import backtest_models, build_monthly_series, _user_expense_rows


def run_forecast_eval(chart_path: str | None = None) -> list[dict]:
    if chart_path is None:
        chart_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "forecast_eval_chart.png")

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "demo_safety@paypilot.in").first()
        today = date.today()
        keys, values = [], []
        uid = user.id if user is not None else None
        if uid is not None:
            rows = _user_expense_rows(db, uid, today)
            keys, values, _ = build_monthly_series(rows, today)
    finally:
        db.close()

    if uid is None or len(values) < 12:
        uid = seed_demo_user()
        db = SessionLocal()
        try:
            today = date.today()
            rows = _user_expense_rows(db, uid, today)
            keys, values, _ = build_monthly_series(rows, today)
        finally:
            db.close()

    best_model, metrics_map, _ = backtest_models(keys, values)
    table = sorted(metrics_map.values(), key=lambda r: r["mae"])

    print("\nPayPilot Monthly Spending Forecast — Rolling-Origin Backtest")
    print(f"History months evaluated: {len(values)} | Best model: {best_model}")
    print("-" * 56)
    print(f"{'Model':<22} {'MAE (INR)':>12} {'MAPE (%)':>10} {'Folds':>8}")
    print("-" * 56)
    for row in table:
        marker = " *" if row["model"] == best_model else ""
        print(f"{row['model'] + marker:<22} {row['mae']:>12.2f} {row['mape']:>10.2f} {row['samples']:>8}")
    print("-" * 56)

    # Save comparison bar chart
    models = [r["model"] for r in table]
    maes = [r["mae"] for r in table]
    colors = ["#34D399" if m == best_model else "#64748B" for m in models]

    fig, ax = plt.subplots(figsize=(8, 4.2))
    bars = ax.bar(models, maes, color=colors)
    ax.set_title("Monthly Spending Forecast Backtest (Lower MAE is Better)")
    ax.set_ylabel("Mean Absolute Error (INR)")
    ax.set_xlabel("Model")
    for bar, val in zip(bars, maes):
        ax.text(bar.get_x() + bar.get_width() / 2, val, f"₹{val:,.0f}", ha="center", va="bottom", fontsize=9)
    plt.tight_layout()
    plt.savefig(chart_path, dpi=140)
    plt.close(fig)
    print(f"Saved evaluation chart to: {chart_path}\n")
    return table


if __name__ == "__main__":
    run_forecast_eval()

