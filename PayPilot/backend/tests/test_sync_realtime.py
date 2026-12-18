"""Integration tests for single-source-of-truth delta sync, idempotency, conflicts, and WebSocket isolation."""

from datetime import datetime, timedelta

import pytest
from starlette.testclient import TestClient


def _register(client: TestClient, email: str, name: str = "Sync User") -> tuple[str, int]:
    res = client.post(
        "/register",
        json={
            "name": name,
            "email": email,
            "phone": "9876543210",
            "password": "Password123!",
        },
    )
    assert res.status_code in (200, 201), res.text
    data = res.json()
    return data["access_token"], data["user_id"]


def test_web_add_edit_delete_propagates_to_mobile_via_ws_and_delta_sync(client: TestClient):
    token, _ = _register(client, "sync_web_mobile@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Initial snapshot cursor for mobile client
    snap = client.get("/api/sync/changes", headers=headers).json()
    cursor = snap["cursor"]

    with client.websocket_connect(f"/ws/events?token={token}") as mobile_ws:
        # 1. Add on Web
        created = client.post(
            "/transactions",
            headers=headers,
            json={"amount": 450.0, "merchant": "Swiggy", "category": "Food & Dining"},
        )
        assert created.status_code == 201
        tx_id = created.json()["id"]

        evt = mobile_ws.receive_json()
        assert evt["entity"] == "transaction"
        assert evt["id"] == tx_id
        assert evt["action"] == "upsert"

        delta = client.get(f"/api/sync/changes?cursor={cursor}", headers=headers).json()
        cursor = delta["cursor"]
        assert any(c["entity"] == "transaction" and c["id"] == tx_id and c["action"] == "upsert" for c in delta["changes"])

        # 2. Edit on Web
        edited = client.put(
            f"/transactions/{tx_id}",
            headers=headers,
            json={"amount": 525.0, "merchant": "Swiggy Instamart"},
        )
        assert edited.status_code == 200

        evt2 = mobile_ws.receive_json()
        assert evt2["entity"] == "transaction"
        assert evt2["id"] == tx_id
        assert evt2["action"] == "upsert"

        delta2 = client.get(f"/api/sync/changes?cursor={cursor}", headers=headers).json()
        cursor = delta2["cursor"]
        rec = next(c["record"] for c in delta2["changes"] if c["id"] == tx_id)
        assert rec["amount"] == 525.0
        assert rec["merchant"] == "Swiggy Instamart"

        # 3. Delete on Web (soft delete propagates)
        deleted = client.delete(f"/transactions/{tx_id}", headers=headers)
        assert deleted.status_code == 200

        evt3 = mobile_ws.receive_json()
        assert evt3["entity"] == "transaction"
        assert evt3["id"] == tx_id
        assert evt3["action"] == "delete"

        delta3 = client.get(f"/api/sync/changes?cursor={cursor}", headers=headers).json()
        assert any(c["id"] == tx_id and c["action"] == "delete" for c in delta3["changes"])
        assert client.get("/transactions", headers=headers).json() == []


def test_mobile_add_propagates_to_web_and_dashboard_totals_match(client: TestClient):
    token, _ = _register(client, "sync_mobile_web@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    with client.websocket_connect(f"/ws/events?token={token}") as web_ws:
        # Mobile creates a transaction
        res = client.post(
            "/transactions",
            headers={**headers, "Idempotency-Key": "mob-uuid-1"},
            json={
                "amount": 1200.0,
                "merchant": "Metro Mart",
                "category": "Groceries",
                "client_uuid": "mob-uuid-1",
            },
        )
        assert res.status_code == 201
        tx_id = res.json()["id"]

        evt = web_ws.receive_json()
        assert evt["entity"] == "transaction"
        assert evt["id"] == tx_id

    # Dashboard totals on web and mobile use identical server endpoint
    web_dash = client.get("/dashboard", headers=headers).json()
    mobile_dash = client.get("/dashboard", headers=headers).json()
    assert web_dash["this_month_spending"] == 1200.0
    assert web_dash["this_month_spending"] == mobile_dash["this_month_spending"]
    assert web_dash["financial_health_score"] == mobile_dash["financial_health_score"]


def test_offline_create_with_idempotency_creates_exactly_one_record(client: TestClient):
    token, _ = _register(client, "sync_idem@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Simulate mobile reconnecting and retrying the same offline op twice
    op = {
        "entity": "transaction",
        "action": "create",
        "client_uuid": "offline-tx-999",
        "idempotency_key": "offline-tx-999",
        "data": {"amount": 299.0, "merchant": "Offline Cafe", "category": "Food & Dining"},
    }
    r1 = client.post("/api/sync/push", headers=headers, json={"operations": [op]})
    r2 = client.post("/api/sync/push", headers=headers, json={"operations": [op]})
    assert r1.status_code == 200
    assert r2.status_code == 200

    txs = client.get("/transactions", headers=headers).json()
    assert len(txs) == 1
    assert txs[0]["merchant"] == "Offline Cafe"


def test_conflict_last_write_wins_and_reports_conflict(client: TestClient):
    token, _ = _register(client, "sync_conflict@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    created = client.post(
        "/transactions",
        headers=headers,
        json={"amount": 100.0, "merchant": "Bookshop", "category": "Shopping"},
    ).json()
    tx_id = created["id"]
    old_ts = created["updated_at"]

    # Device A updates first
    upd_a = client.put(
        f"/transactions/{tx_id}",
        headers=headers,
        json={"amount": 150.0, "merchant": "Bookshop A"},
    )
    assert upd_a.status_code == 200

    # Device B was offline with stale base_updated_at and older client_updated_at
    older_client_ts = (datetime.fromisoformat(old_ts) - timedelta(seconds=5)).isoformat()
    push_b = client.post(
        "/api/sync/push",
        headers=headers,
        json={
            "operations": [
                {
                    "entity": "transaction",
                    "action": "update",
                    "id": tx_id,
                    "base_updated_at": old_ts,
                    "client_updated_at": older_client_ts,
                    "data": {"amount": 200.0, "merchant": "Bookshop B"},
                }
            ]
        },
    ).json()

    assert len(push_b["conflicts"]) == 1
    assert push_b["conflicts"][0]["resolution"] == "server_wins_last_write"
    # Server kept Device A's newer write
    txs = client.get("/transactions", headers=headers).json()
    assert txs[0]["amount"] == 150.0
    assert txs[0]["merchant"] == "Bookshop A"


def test_websocket_and_sync_strict_per_user_isolation(client: TestClient):
    token_a, _ = _register(client, "user_a_iso@example.com", name="User A")
    token_b, _ = _register(client, "user_b_iso@example.com", name="User B")

    with client.websocket_connect(f"/ws/events?token={token_a}") as ws_a:
        # User B creates a transaction
        res_b = client.post(
            "/transactions",
            headers={"Authorization": f"Bearer {token_b}"},
            json={"amount": 999.0, "merchant": "Secret Store"},
        )
        assert res_b.status_code == 201

        # User A creates its own transaction; first event received by User A must be User A's own
        res_a = client.post(
            "/transactions",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"amount": 50.0, "merchant": "Public Cafe"},
        )
        assert res_a.status_code == 201
        tx_a_id = res_a.json()["id"]

        evt = ws_a.receive_json()
        assert evt["id"] == tx_a_id

        # User A's delta sync must never include User B's record
        snap_a = client.get("/api/sync/changes", headers={"Authorization": f"Bearer {token_a}"}).json()
        merchants_a = [c["record"].get("merchant") for c in snap_a["changes"] if c["entity"] == "transaction"]
        assert "Secret Store" not in merchants_a
        assert "Public Cafe" in merchants_a

    # Invalid token must be rejected
    with pytest.raises(Exception):
        with client.websocket_connect("/ws/events?token=invalid.jwt.token"):
            pass

