from datetime import date
from unittest.mock import patch

from models import User
from modules.affordability import evaluate_affordability
from modules.auto_categorizer import (
    categorize_merchant,
    categorize_with_source,
    create_custom_category,
    save_merchant_rule,
)
from modules.sms_reader import (
    confirm_sms_item,
    is_otp_or_promo,
    parse_sender_id,
    parse_sms_message,
    process_and_store_sms,
    redact_sensitive_text,
    reject_sms_item,
)


def _register_and_auth(client, email="aarav@example.com"):
    res = client.post(
        "/register",
        json={
            "name": "Aarav Sharma",
            "email": email,
            "phone": "+919876543210",
            "password": "password123",
        },
    )
    assert res.status_code == 201
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# --- 1. Auth & User Isolation ---
def test_register_duplicate_and_login(client):
    headers = _register_and_auth(client, "dup@example.com")
    assert "Authorization" in headers

    dup = client.post(
        "/register",
        json={
            "name": "Other",
            "email": "dup@example.com",
            "phone": "+919999999999",
            "password": "password123",
        },
    )
    assert dup.status_code == 400

    bad = client.post("/login", json={"email": "dup@example.com", "password": "wrong"})
    assert bad.status_code == 401


# --- 2. Credits Never Counted as Spending ---
def test_credits_excluded_from_totals_and_statements(client):
    headers = _register_and_auth(client, "credit@example.com")
    today = date.today().isoformat()

    client.post(
        "/transactions",
        headers=headers,
        json={
            "amount": 500,
            "merchant": "Swiggy",
            "tx_type": "DEBIT",
            "transaction_date": today,
        },
    )
    client.post(
        "/transactions",
        headers=headers,
        json={
            "amount": 50000,
            "merchant": "Employer Salary",
            "tx_type": "CREDIT",
            "transaction_date": today,
        },
    )

    dash = client.get("/dashboard", headers=headers).json()
    assert dash["this_month_spending"] == 500.0
    assert dash["profile_incomplete"] is True

    stmt = client.get("/statements/summary", headers=headers).json()
    assert stmt["total_spending"] == 500.0
    assert stmt["total_credits"] == 50000.0
    assert stmt["transaction_count"] == 2


# --- 3. SMS Sender Gate, OTP/Promo Gate & Bank Formats ---
def test_sms_sender_gate():
    assert parse_sender_id("AX-HDFCBK-S")[0] is True
    assert parse_sender_id("SBIINB")[0] is True
    assert parse_sender_id("")[0] is False
    assert parse_sender_id("UNKNOWN")[0] is False
    assert parse_sender_id("AX-HDFCBK-P")[0] is False


def test_sms_otp_and_promo_gates():
    assert is_otp_or_promo("482910 is your OTP for HDFC Bank txn")[0] is True
    assert is_otp_or_promo("Pre-approved personal loan! Apply now!")[0] is True
    # Real debit alert ending with 'Do not share OTP' must NOT be skipped
    real = "Rs.1250.00 debited from A/c XX4321 on 30-09-26 to swiggy@ybl. Ref 9988776655. Do not share OTP/CVV."
    assert is_otp_or_promo(real)[0] is False


def test_sms_bank_formats_and_first_action_word():
    # HDFC debit with balance (balance must NOT be extracted as amount)
    hdfc = parse_sms_message(
        "AX-HDFCBK-S",
        "Rs.450.00 debited from A/c XX1234 on 30-09-26 to swiggy@ybl. UPI Ref 627384910234. Avl Bal Rs 18,400.00.",
    )
    assert hdfc["accepted"] is True
    assert hdfc["amount"] == 450.0
    assert hdfc["tx_type"] == "DEBIT"
    assert hdfc["merchant"] == "Swiggy"
    assert hdfc["reference_id"] == "627384910234"
    assert "[BAL_REDACTED]" in hdfc["redacted_message"]

    # SBI debit where 'credited' appears later ("debited ... SWIGGY credited")
    sbi = parse_sms_message(
        "SBIINB",
        "Dear Customer, Your A/C X5678 is debited by Rs 890.00 on 30Sep26 transfer to SWIGGY credited. Ref No 112233445566.",
    )
    assert sbi["amount"] == 890.0
    assert sbi["tx_type"] == "DEBIT"

    # ICICI credit
    icici = parse_sms_message(
        "ICICIB",
        "ICICI Bank Acct XX9012 credited with Rs 15,000.00 on 30-Sep-2026 from ACME CORP. UPI Ref 776655443322.",
    )
    assert icici["amount"] == 15000.0
    assert icici["tx_type"] == "CREDIT"

    # Axis & Kotak
    axis = parse_sms_message(
        "AXISBK",
        "INR 320.00 spent on Axis Bank Card XX4455 at ZOMATO on 30-09-26. Ref 445566778899.",
    )
    assert axis["amount"] == 320.0
    assert axis["tx_type"] == "DEBIT"

    kotak = parse_sms_message(
        "KOTAKB",
        "Sent Rs.250 from Kotak Bank AC XX7788 to 9876543210@ybl on 30-09-26. UPI Ref 556677889900.",
    )
    assert kotak["amount"] == 250.0
    assert kotak["merchant"] == "UPI Transfer"
    assert kotak["needs_confirmation"] is True


def test_sms_redaction():
    raw = "Rs 500 debited from 1234567890123456 on +919876543210. Visit https://bank.in/x Avl Bal Rs 25,000"
    red = redact_sensitive_text(raw)
    assert "1234567890123456" not in red
    assert "9876543210" not in red
    assert "https://bank.in" not in red
    assert "25,000" not in red


def test_sms_duplicates_and_confirm_reject(db_session):
    u = User(name="U", email="sms@example.com", phone="9876543210", password_hash="h")
    db_session.add(u)
    db_session.commit()
    db_session.refresh(u)

    msg1 = "Rs.300.00 debited from A/c XX1234 on 30-09-26 to swiggy@ybl. UPI Ref 100000000001."
    r1 = process_and_store_sms(db_session, u.id, "HDFCBK", msg1)
    assert r1["status"] == "saved"

    # Same ref ID -> skipped
    r2 = process_and_store_sms(db_session, u.id, "HDFCBK", msg1)
    assert r2["status"] == "duplicate_skipped"

    # Different ref ID -> NOT merged (saved as second purchase)
    msg_diff_ref = "Rs.300.00 debited from A/c XX1234 on 30-09-26 to swiggy@ybl. UPI Ref 100000000002."
    r3 = process_and_store_sms(db_session, u.id, "HDFCBK", msg_diff_ref)
    assert r3["status"] == "saved"

    # Unsure SMS -> pending review -> confirm once, refuse double confirm
    unsure = "Rs.999.00 debited from A/c XX1234 on 30-09-26. UPI Ref 100000000003."
    r4 = process_and_store_sms(db_session, u.id, "HDFCBK", unsure)
    assert r4["status"] == "pending_review"
    qid = r4["queue_id"]
    tx = confirm_sms_item(db_session, u.id, qid, merchant="Chaayos", category="Food")
    assert tx.merchant == "Chaayos"
    try:
        confirm_sms_item(db_session, u.id, qid)
        assert False, "Should refuse double confirm"
    except ValueError:
        pass

    # Rejected SMS never comes back when identical text is re-sent
    unsure2 = "Rs.777.00 debited from A/c XX1234 on 30-09-26. UPI Ref 100000000004."
    r5 = process_and_store_sms(db_session, u.id, "HDFCBK", unsure2)
    reject_sms_item(db_session, u.id, r5["queue_id"])
    r6 = process_and_store_sms(db_session, u.id, "HDFCBK", unsure2)
    assert r6["status"] == "duplicate_skipped"


def test_sms_ai_fallback_rejects_hallucinated_number():
    with (
        patch("modules.sms_reader.ai_client.is_configured", return_value=True),
        patch(
            "modules.sms_reader.ai_client.call_json",
            return_value={
                "is_transaction": True,
                "amount": 99999,
                "type": "DEBIT",
                "merchant": "Test",
                "confidence": 0.95,
            },
        ),
    ):
        res = parse_sms_message("HDFCBK", "Your card ending 1234 was used at Cafe.")
        # 99999 is not in original message, so it must be rejected
        assert res["amount"] is None
        assert res["needs_confirmation"] is True


# --- 4. Auto-Categorizer Whole-Word & Learning ---
def test_categorizer_whole_word_and_learning(db_session):
    u = User(name="Cat", email="cat@example.com", phone="9876543210", password_hash="h")
    db_session.add(u)
    db_session.commit()
    db_session.refresh(u)

    # "vi" must NOT match "Vivek", "ola" must NOT match "Cola"
    assert categorize_merchant(db_session, u.id, "Vivek") == "Other"
    assert categorize_merchant(db_session, u.id, "Coca Cola") == "Other"
    assert categorize_merchant(db_session, u.id, "Swiggy") == "Food"
    assert categorize_merchant(db_session, u.id, "IRCTC") == "Travel"
    assert categorize_merchant(db_session, u.id, "Airtel") == "Bills"

    # Custom category clash check
    try:
        create_custom_category(db_session, u.id, "food")
        assert False, "Should reject clash with default category"
    except ValueError:
        pass

    # Learning rule
    save_merchant_rule(db_session, u.id, "Vivek", "Shopping")
    cat, src, _ = categorize_with_source(db_session, u.id, "Vivek")
    assert cat == "Shopping"
    assert src == "user_rule_exact"


# --- 5. Affordability Verdicts & AI Guard ---
def test_affordability_verdicts_and_ai_guard(db_session):
    # Incomplete profile -> NEED_MORE_INFO
    u = User(name="Aff", email="aff@example.com", phone="9876543210", password_hash="h")
    db_session.add(u)
    db_session.commit()
    db_session.refresh(u)
    res_inc = evaluate_affordability(db_session, u, "I want to buy a ₹40,000 phone")
    assert res_inc["verdict"] == "NEED_MORE_INFO"

    # Almost broke -> NEVER say YES_NOW
    u.monthly_income = 30000
    u.fixed_expenses = 20000
    u.emergency_fund = (
        42000  # buffer is max(10000, 2*20000) = 40000 -> spendable_now = 2000
    )
    db_session.commit()
    res_save = evaluate_affordability(db_session, u, "I want to buy a ₹40,000 phone")
    assert res_save["verdict"] == "SAVE_FIRST"

    # AI output guard: hallucinated rupee number or "you can afford" when verdict != YES_NOW must be discarded
    with (
        patch("modules.affordability.ai_client.is_configured", return_value=True),
        patch(
            "modules.affordability.ai_client.call_text",
            return_value="You can afford this! Just spend ₹99,999 right now.",
        ),
    ):
        res_guard = evaluate_affordability(
            db_session, u, "I want to buy a ₹40,000 phone"
        )
        assert "₹99,999" not in res_guard["explanation"]
        assert "you can afford" not in res_guard["explanation"].lower()
        assert res_guard["explanation"].endswith(
            "This is a suggestion, not financial advice."
        )

    # Rich buffer -> YES_NOW
    u.emergency_fund = 200000
    db_session.commit()
    res_yes = evaluate_affordability(db_session, u, "I want to buy a ₹40,000 phone")
    assert res_yes["verdict"] == "YES_NOW"


# --- 6. Budgets, Receipt Scanner & Chat ---
def test_budgets_receipts_and_chat(client):
    headers = _register_and_auth(client, "full@example.com")

    # Set budget 1000 for Food
    client.post(
        "/budgets", headers=headers, json={"category": "Food", "limit_amount": 1000}
    )

    # Chat expense logging
    chat = client.post(
        "/chat", headers=headers, json={"message": "spent 600 on lunch at Chaayos"}
    ).json()
    assert chat["added_transaction"]["amount"] == 600.0
    assert chat["added_transaction"]["category"] == "Food"

    # Budget alert at >= 50%
    budgets = client.get("/budgets", headers=headers).json()
    assert budgets[0]["alert_level"] == "50% reached"

    # Receipt parse & save
    rcpt = client.post(
        "/api/receipts/parse",
        headers=headers,
        json={"ocr_text": "Chaayos Cafe\nChai 150\nGST 15\nTotal 165"},
    ).json()
    assert rcpt["total_amount"] == 165.0
    saved = client.post(
        "/api/receipts/save",
        headers=headers,
        json={
            "shop_name": rcpt["shop_name"],
            "total_amount": rcpt["total_amount"],
            "tax_amount": rcpt["tax_amount"],
        },
    )
    assert saved.status_code == 201


# --- 7. Friend Ledger (Shared Money Tracker) ---
def test_friend_ledger_balance_splits_rules_bulk_and_reconciliation(client):
    headers = _register_and_auth(client, "ledger@example.com")
    today = date.today().isoformat()

    # Link a bank account with ₹50,000 balance
    client.post(
        "/bank-accounts",
        headers=headers,
        json={
            "bank_name": "HDFC Bank",
            "account_number_mask": "XX1234",
            "balance": 50000,
        },
    )

    # Add friend Rohan with ₹5,000 opening balance
    p_res = client.post(
        "/api/ledger/people",
        headers=headers,
        json={"name": "Rohan", "opening_balance": 5000, "opening_date": today},
    )
    assert p_res.status_code == 201
    rohan_id = p_res.json()["id"]

    # Credit from Rohan (₹3,000) -> Rohan's balance becomes 8,000; never user spending
    client.post(
        "/transactions",
        headers=headers,
        json={
            "amount": 3000,
            "merchant": "Rohan Transfer",
            "tx_type": "CREDIT",
            "transaction_date": today,
            "owner_type": "PERSON",
            "ledger_person_id": rohan_id,
        },
    )

    # Debit for Rohan only (₹1,000) -> Rohan's balance becomes 7,000; never user spending
    client.post(
        "/transactions",
        headers=headers,
        json={
            "amount": 1000,
            "merchant": "Rohan Cab",
            "tx_type": "DEBIT",
            "transaction_date": today,
            "owner_type": "PERSON",
            "ledger_person_id": rohan_id,
        },
    )

    # Shared 50/50 dinner (₹2,000) -> Rohan's balance becomes 6,000; user spending = ₹1,000
    client.post(
        "/transactions",
        headers=headers,
        json={
            "amount": 2000,
            "merchant": "Barbeque Nation",
            "tx_type": "DEBIT",
            "transaction_date": today,
            "owner_type": "SHARED",
            "ledger_person_id": rohan_id,
            "split_percent": 50,
        },
    )

    # Dashboard spending must ONLY count user's ₹1,000 share of the shared dinner
    dash = client.get("/dashboard", headers=headers).json()
    assert dash["this_month_spending"] == 1000.0

    # Summary: bank 50,000, Rohan 6,000 -> user's own money 44,000, difference 0
    summary = client.get("/api/ledger/summary", headers=headers).json()
    assert summary["bank_balance"] == 50000.0
    assert summary["total_people_balance"] == 6000.0
    assert summary["user_own_money"] == 44000.0
    assert summary["difference"] == 0.0
    assert summary["reconciled"] is True

    # Create ledger rule for 'rohan@ybl' and apply to SMS
    r_res = client.post(
        "/api/ledger/rules",
        headers=headers,
        json={
            "ledger_person_id": rohan_id,
            "match_type": "UPI_ID",
            "match_value": "rohan",
            "owner_type": "PERSON",
            "apply_to_existing": False,
        },
    )
    assert r_res.status_code == 201

    sms_res = client.post(
        "/api/sms/process",
        headers=headers,
        json={
            "sender_id": "AX-HDFCBK-S",
            "message": "Rs.500.00 debited from A/c XX1234 on 30-09-26 to rohan@ybl. UPI Ref 889977665544.",
        },
    )
    assert sms_res.json()["status"] == "saved"

    # Overdraft warning when sending more than friend's balance
    big_tx = client.post(
        "/transactions",
        headers=headers,
        json={
            "amount": 20000,
            "merchant": "Big Transfer",
            "tx_type": "DEBIT",
            "transaction_date": today,
        },
    ).json()
    retag = client.put(
        f"/api/transactions/{big_tx['id']}/owner",
        headers=headers,
        json={"owner_type": "PERSON", "ledger_person_id": rohan_id},
    ).json()
    assert retag["warning"] is not None

    # Bulk tag back to MINE
    bulk = client.post(
        "/api/ledger/bulk-tag",
        headers=headers,
        json={"transaction_ids": [big_tx["id"]], "owner_type": "MINE"},
    ).json()
    assert bulk["updated"] == 1
