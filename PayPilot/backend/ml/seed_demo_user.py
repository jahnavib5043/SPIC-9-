"""
Generate 12+ months of realistic fake transactions for a demo user so Safety Center
(runway, risk score, emergency mode, and ML spending forecast) can be tested and presented.

Usage:
  cd PayPilot/backend
  python -m ml.seed_demo_user
"""

from __future__ import annotations

import calendar
import random
from datetime import date

from auth import hash_password
from database import SessionLocal, init_db
from models import BankAccount, Budget, SafetySettings, Transaction, User
from modules.safety_config import DEFAULT_ESSENTIAL_CATEGORIES


def seed_demo_user(email: str = "demo_safety@paypilot.in", months: int = 14) -> int:
    init_db()
    db = SessionLocal()
    rng = random.Random(42)
    try:
        user = db.query(User).filter(User.email == email).first()
        if user is None:
            user = User(
                name="Demo Safety User",
                email=email,
                phone="+919876543210",
                password_hash=hash_password("DemoUser123"),
                monthly_income=85000.0,
                fixed_expenses=24000.0,
                emergency_fund=110000.0,
                monthly_budget=48000.0,
                savings_goal=20000.0,
            )
            db.add(user)
            db.commit()
            db.refresh(user)

        # Clear existing transactions for clean idempotent re-seeding
        db.query(Transaction).filter(Transaction.user_id == user.id).delete()
        db.query(BankAccount).filter(BankAccount.user_id == user.id).delete()
        db.query(Budget).filter(Budget.user_id == user.id).delete()
        db.commit()

        today = date.today()
        cur_ym = f"{today.year:04d}-{today.month:02d}"
        db.add(BankAccount(user_id=user.id, bank_name="HDFC Savings", account_number_mask="XX4321", balance=110000.0))
        for cat, lim in [("Food", 9000.0), ("Shopping", 6000.0), ("Entertainment", 3500.0), ("Bills", 5000.0)]:
            db.add(Budget(user_id=user.id, category=cat, limit_amount=lim, month_year=cur_ym))

        settings = db.query(SafetySettings).filter(SafetySettings.user_id == user.id).first()
        if settings is None:
            db.add(
                SafetySettings(
                    user_id=user.id,
                    target_months=6,
                    essential_categories=list(DEFAULT_ESSENTIAL_CATEGORIES),
                    emergency_pot_balance=45000.0,
                )
            )

        today = date.today()
        total_ym = today.year * 12 + (today.month - 1)

        for back in range(months, -1, -1):
            ym = total_ym - back
            y, m = ym // 12, (ym % 12) + 1
            last_day = calendar.monthrange(y, m)[1]
            max_day = today.day if back == 0 else last_day

            # Salary credit on 1st
            db.add(
                Transaction(
                    user_id=user.id,
                    amount=85000.0,
                    category="Salary",
                    merchant="Employer Payroll",
                    payment_method="Bank",
                    transaction_date=date(y, m, 1),
                    tx_type="CREDIT",
                    owner_type="MINE",
                )
            )
            # Recurring bills
            recurring_items = [
                (3, 18000.0, "Rent", "Apex Residency Rent"),
                (5, 6000.0, "EMI", "HDFC Loan EMI"),
                (7, 1499.0, "Bills", "Airtel Fiber"),
                (10, 649.0, "Entertainment", "Netflix India"),
                (12, 199.0, "Entertainment", "Spotify India"),
            ]
            for d_num, amt, cat, merch in recurring_items:
                if d_num <= max_day:
                    db.add(
                        Transaction(
                            user_id=user.id,
                            amount=amt,
                            category=cat,
                            merchant=merch,
                            payment_method="UPI",
                            transaction_date=date(y, m, d_num),
                            is_recurring=True,
                            tx_type="DEBIT",
                            owner_type="MINE",
                        )
                    )

            # Variable daily expenses (food, travel, shopping, medical)
            seasonal = 1.12 if m in (10, 11, 12) else 1.0
            for d_num in range(2, max_day + 1, 2):
                dt = date(y, m, d_num)
                food_amt = round(rng.uniform(280, 650) * seasonal, 2)
                db.add(
                    Transaction(
                        user_id=user.id,
                        amount=food_amt,
                        category="Food",
                        merchant=rng.choice(["Swiggy", "Zomato", "BigBasket", "Zepto"]),
                        payment_method="UPI",
                        transaction_date=dt,
                        tx_type="DEBIT",
                        owner_type="MINE",
                    )
                )
                if d_num % 6 == 0:
                    db.add(
                        Transaction(
                            user_id=user.id,
                            amount=round(rng.uniform(900, 3200) * seasonal, 2),
                            category=rng.choice(["Shopping", "Travel", "Medical"]),
                            merchant=rng.choice(["Amazon India", "Uber", "Apollo Pharmacy", "Flipkart"]),
                            payment_method="Card",
                            transaction_date=dt,
                            tx_type="DEBIT",
                            owner_type="MINE",
                        )
                    )

        db.commit()
        uid = user.id
        print(f"Seeded {months + 1} months of demo transactions for {email} (password: DemoUser123)")
        return uid
    finally:
        db.close()


if __name__ == "__main__":
    seed_demo_user()

