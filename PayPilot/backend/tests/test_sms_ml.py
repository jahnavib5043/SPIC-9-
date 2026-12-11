from unittest.mock import patch

from ml import predictor
from modules import sms_reader


def _auth_header(client, email="mltest@paypilot.in"):
    res = client.post(
        "/register",
        json={
            "name": "ML Tester",
            "email": email,
            "phone": "+919876543210",
            "password": "Password123",
        },
    )
    if res.status_code == 201:
        token = res.json()["access_token"]
    else:
        token = client.post(
            "/login", json={"email": email, "password": "Password123"}
        ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_ml_model_extracts_unseen_noisy_sms():
    predictor.clear_model_cache()
    # Noisy abbreviated format with no Rs./INR prefix and merchant before amount
    msg = "txn Zepto Groceries amt 645.50 debited ac 4321 dt 12-09-26 utr 918273645512"
    parsed = sms_reader.parse_sms_message("AX-HDFCBK-S", msg)

    assert parsed["accepted"] is True
    assert parsed["used_ml"] is True
    assert parsed["extraction_source"] == "ML_MODEL"
    assert parsed["amount"] == 645.50
    assert parsed["tx_type"] == "DEBIT"
    assert "zepto" in parsed["merchant"].lower()
    assert parsed["needs_confirmation"] is True
    assert parsed["confidence"] < 0.8


def test_ml_hallucinated_amount_is_rejected():
    # Simulate ML returning an amount (9999.0) that does NOT exist in the SMS
    fake_ml = {
        "amount": 9999.0,
        "tx_type": "DEBIT",
        "merchant": "Unknown",
        "account_mask": None,
        "reference_id": None,
        "confidence": 0.72,
    }
    msg = "txn alert at Metro Rail ac 1234 dt 12-09-26"
    with patch("modules.sms_reader.predict_sms_fields", return_value=fake_ml):
        parsed = sms_reader.parse_sms_message("AX-SBIINB-S", msg)

    assert parsed["accepted"] is True
    assert parsed["amount"] is None
    assert parsed["needs_confirmation"] is True


def test_ml_missing_model_falls_back_silently(tmp_path):
    missing_path = str(tmp_path / "does_not_exist.pkl")
    with patch.object(predictor, "MODEL_PATH", missing_path):
        predictor.clear_model_cache()
        info = predictor.get_model_info()
        assert info["model_available"] is False

        msg = "txn alert amt 450 debited ac 1234"
        parsed = sms_reader.parse_sms_message("AX-HDFCBK-S", msg)
        assert parsed["accepted"] is True
        assert parsed["used_ml"] is False
        assert parsed["extraction_source"] == "HEURISTIC"
        assert parsed["needs_confirmation"] is True

    predictor.clear_model_cache()


def test_no_external_ai_called_when_ml_succeeds():
    predictor.clear_model_cache()
    msg = "txn Zepto Groceries amt 645.50 debited ac 4321 dt 12-09-26 utr 918273645512"
    with (
        patch("modules.sms_reader.ai_client.is_configured", return_value=True),
        patch("modules.sms_reader.ai_client.call_json") as mock_ai,
    ):
        parsed = sms_reader.parse_sms_message("AX-HDFCBK-S", msg)

    assert parsed["extraction_source"] == "ML_MODEL"
    mock_ai.assert_not_called()


def test_sms_model_info_and_pending_queue_source(client):
    predictor.clear_model_cache()
    headers = _auth_header(client)

    info_res = client.get("/api/sms/model-info")
    assert info_res.status_code == 200
    info = info_res.json()
    assert info["model_available"] is True
    assert info["version"] == "1.0.0"
    assert isinstance(info["test_f1"], float)
    assert info["test_f1"] > 0.7

    noisy_sms = "txn Zepto Groceries amt 645.50 debited ac 4321 dt 12-09-26 utr 918273645512"
    proc = client.post(
        "/api/sms/process",
        headers=headers,
        json={"sender_id": "AX-HDFCBK-S", "message": noisy_sms},
    )
    assert proc.status_code == 200
    assert proc.json()["status"] == "pending_review"

    pending = client.get("/api/sms/pending", headers=headers)
    assert pending.status_code == 200
    items = pending.json()
    assert len(items) >= 1
    assert items[0]["extraction_source"] == "ML_MODEL"

