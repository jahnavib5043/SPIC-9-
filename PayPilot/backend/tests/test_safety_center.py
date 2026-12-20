from datetime import date, timedelta

from auth import create_access_token, hash_password
from models import User
from modules.safety_center import _validate_safety_ai_explanation
from modules.safety_config import RISK_WEIGHTS


def _reg_and_headers(db_session, email: str):
    user = db_session.query(User).filter(User.email == email).first()
    if user is None:
        user = User(
            name=email.split("@")[0],
            email=email,
            phone="+919876543210",
            password_hash=hash_password("Password123"),
        )
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)
    token = create_access_token({"user_id": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}


def _set_profile(client, headers, income=80000, fixed=20000, savings=120000, budget=45000):
    res = client.put(
        "/api/profile/finance",
        headers=headers,
        json={
            "monthly_income": income,
            "fixed_expenses": fixed,
            "emergency_fund": savings,
            "monthly_budget": budget,
            "savings_goal": 15000,
        },
    )
    assert res.status_code == 200


def test_need_more_info_when_profile_incomplete(client, db_session):
    h = _reg_and_headers(db_session, "incomplete_safety@paypilot.in")
    res = client.get("/api/safety/summary", headers=h)
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "NEED_MORE_INFO"
    assert data["risk"]["status"] == "NEED_MORE_INFO"
    assert data["risk"]["score"] is None
    assert data["risk"]["level"] is None


def test_runway_fund_maths_and_pot_lock_in_affordability(client, db_session):
    h = _reg_and_headers(db_session, "runway_math@paypilot.in")
    _set_profile(client, h, income=80000, fixed=20000, savings=100000, budget=50000)

    # Contribute 40,000 to emergency pot
    pot_res = client.post("/api/safety/pot/contribute", headers=h, json={"amount": 40000})
    assert pot_res.status_code == 200
    rw = pot_res.json()
    # available_savings = 100,000 (cash) + 40,000 (pot) = 140,000; monthly_essentials = 20,000 -> runway = 7.0 mo
    assert rw["monthly_essentials"] == 20000.0
    assert rw["runway_months"] == 7.0
    assert rw["runway_days"] == 210
    assert rw["emergency_fund_target"] == 120000.0  # 6 * 20,000
    assert rw["emergency_fund_gap"] == 0.0

    # Affordability module must exclude locked pot (100,000 - 40,000 = 60,000)
    aff = client.post("/api/affordability/check", headers=h, json={"query": "Can I buy a bike for ₹20,000?"})
    assert aff.status_code == 200
    assert aff.json()["numbers"]["current_savings"] == 60000.0

    # Withdraw requires reason + confirmation and creates an Emergency transaction
    wd = client.post(
        "/api/safety/pot/withdraw",
        headers=h,
        json={"amount": 5000, "reason": "Medical", "confirmed": True},
    )
    assert wd.status_code == 200
    assert wd.json()["category"] == "Emergency"
    assert wd.json()["runway"]["emergency_pot"] == 35000.0


def test_friend_money_and_credits_excluded_from_savings_and_spending(client, db_session):
    h = _reg_and_headers(db_session, "ledger_excl@paypilot.in")
    _set_profile(client, h, income=60000, fixed=15000, savings=50000, budget=40000)

    # Link bank with 100,000 and add Friend Ledger person with 40,000 opening balance
    b_res = client.post("/bank-accounts", headers=h, json={"bank_name": "SBI", "account_number_mask": "XX1111", "balance": 100000})
    assert b_res.status_code in (200, 201)
    client.post("/api/ledger/people", headers=h, json={"name": "Ravi", "opening_balance": 40000})

    # Add a CREDIT (salary/refund) and a SHARED expense (50% friend share)
    today = date.today().isoformat()
    client.post(
        "/transactions",
        headers=h,
        json={"amount": 50000, "merchant": "Refund", "category": "Other", "tx_type": "CREDIT", "transaction_date": today},
    )
    client.post(
        "/transactions",
        headers=h,
        json={
            "amount": 2000,
            "merchant": "Dinner Split",
            "category": "Food",
            "tx_type": "DEBIT",
            "owner_type": "SHARED",
            "split_percent": 50,
            "transaction_date": today,
        },
    )

    summary = client.get("/api/safety/summary", headers=h).json()
    # my_cash = 100,000 - 40,000 = 60,000 (never 100,000)
    assert summary["runway"]["my_cash"] == 60000.0
    # spent_so_far must exclude 50,000 CREDIT and count only 50% of 2,000 SHARED = 1,000
    assert summary["forecast"]["spent_so_far"] == 1000.0


def test_risk_score_bounds_and_increases_when_savings_drop_or_spend_rises(client, db_session):
    h = _reg_and_headers(db_session, "risk_dir@paypilot.in")
    _set_profile(client, h, income=100000, fixed=25000, savings=200000, budget=60000)

    s1 = client.get("/api/safety/summary", headers=h).json()["risk"]
    assert s1["status"] == "OK"
    assert 0 <= s1["score"] <= 100
    for f in s1["factors"]:
        assert 0 <= f["points"] <= RISK_WEIGHTS[f["key"]]

    # Drop savings & raise spending -> risk score must increase
    _set_profile(client, h, income=100000, fixed=25000, savings=10000, budget=60000)
    client.post(
        "/transactions",
        headers=h,
        json={"amount": 55000, "merchant": "Big Spend", "category": "Shopping", "tx_type": "DEBIT", "transaction_date": date.today().isoformat()},
    )
    s2 = client.get("/api/safety/summary", headers=h).json()["risk"]
    assert s2["score"] > s1["score"]


def test_forecast_cold_start_and_backtest_range_invariant(client, db_session):
    h = _reg_and_headers(db_session, "forecast_cold@paypilot.in")
    _set_profile(client, h, income=70000, fixed=20000, savings=80000, budget=40000)
    client.post(
        "/transactions",
        headers=h,
        json={"amount": 5000, "merchant": "Groceries", "category": "Food", "tx_type": "DEBIT", "transaction_date": date.today().isoformat()},
    )
    fc = client.get("/api/forecast/monthly", headers=h).json()
    assert fc["model_used"] == "run_rate"
    assert fc["low_confidence"] is True
    assert "Low confidence" in fc["confidence_note"]
    assert fc["month_end"]["low"] <= fc["month_end"]["expected"] <= fc["month_end"]["high"]
    assert fc["next_4_weeks"]["low"] <= fc["next_4_weeks"]["expected"] <= fc["next_4_weeks"]["high"]
    assert fc["next_month"]["low"] <= fc["next_month"]["expected"] <= fc["next_month"]["high"]

    # Add 5 months of history -> backtest selects lowest-MAE model
    today = date.today()
    for m_back in range(1, 6):
        d = today - timedelta(days=30 * m_back)
        client.post(
            "/transactions",
            headers=h,
            json={"amount": 18000 + m_back * 500, "merchant": "Monthly", "category": "Food", "tx_type": "DEBIT", "transaction_date": d.isoformat()},
        )
    fc2 = client.get("/api/forecast/monthly", headers=h).json()
    assert fc2["low_confidence"] is False
    best_by_mae = min(fc2["model_comparison"], key=lambda x: x["mae"])["model"]
    assert fc2["model_used"] == best_by_mae
    assert fc2["month_end"]["low"] <= fc2["month_end"]["expected"] <= fc2["month_end"]["high"]


def test_emergency_plan_never_cuts_essentials_and_ai_guard_and_isolation(client, db_session):
    h1 = _reg_and_headers(db_session, "user_one@paypilot.in")
    h2 = _reg_and_headers(db_session, "user_two@paypilot.in")
    _set_profile(client, h1, income=80000, fixed=20000, savings=90000, budget=45000)
    _set_profile(client, h2, income=50000, fixed=15000, savings=30000, budget=30000)

    today = date.today().isoformat()
    client.post("/transactions", headers=h1, json={"amount": 4000, "merchant": "Apollo", "category": "Medical", "tx_type": "DEBIT", "transaction_date": today})
    client.post("/transactions", headers=h1, json={"amount": 3000, "merchant": "Amazon", "category": "Shopping", "tx_type": "DEBIT", "transaction_date": today})

    plan = client.post("/api/safety/emergency-mode", headers=h1, json={"enabled": True}).json()
    cut_cats = {c["category"] for c in plan["non_essential_cuts"]}
    assert "Medical" not in cut_cats
    assert "Shopping" in cut_cats

    # AI guard discards invented rupee amounts and contradictions
    assert _validate_safety_ai_explanation("Your risk is High because ₹999,999 is missing.", "High", {80000.0}) is False
    assert _validate_safety_ai_explanation("Everything is completely safe and low risk.", "Critical", {80000.0}) is False
    assert _validate_safety_ai_explanation("Your income is ₹80,000.", "Moderate", {80000.0}) is True

    # User 2 cannot mark User 1's alerts as read
    s1 = client.get("/api/safety/summary", headers=h1).json()
    if s1["alerts"]:
        aid = s1["alerts"][0]["id"]
        forbidden = client.post(f"/api/safety/alerts/{aid}/read", headers=h2)
        assert forbidden.status_code == 404

