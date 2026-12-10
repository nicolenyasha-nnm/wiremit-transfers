from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.db import DatabaseClient, init_sqlite_schema
from app.main import create_app


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    db_file = tmp_path / "test_wiremit.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    init_sqlite_schema(db_url)
    db = DatabaseClient(db_url)

    with db.connection() as conn:
        conn.execute(
            "INSERT INTO customers (id, full_name, email, phone) VALUES (1, 'Tendai Moyo', 'tendai@example.com', '+263771000001')"
        )
        conn.execute(
            "INSERT INTO customers (id, full_name, email, phone) VALUES (2, 'Rumbi Chikwanda', 'rumbi@example.com', '+263771000002')"
        )
        conn.execute(
            "INSERT INTO recipients (id, customer_id, full_name, account_number) VALUES (1, 1, 'Nyasha Moyo', 'ACC-1001')"
        )
        conn.execute(
            "INSERT INTO recipients (id, customer_id, full_name, account_number) VALUES (2, 2, 'Tinashe Chikwanda', 'ACC-2001')"
        )
        conn.execute(
            """
            INSERT INTO transfers (id, customer_id, recipient_id, amount, fee, total, status, created_at)
            VALUES (1, 1, 1, 200.00, 6.00, 206.00, 'PAID', '2026-12-01T10:00:00')
            """
        )
        conn.execute(
            """
            INSERT INTO transfers (id, customer_id, recipient_id, amount, fee, total, status, created_at)
            VALUES (2, 1, 1, 50.00, 2.00, 52.00, 'PENDING', '2026-12-02T10:00:00')
            """
        )

    app = create_app(db_client=db)
    return TestClient(app)


def test_health_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_db_unreachable() -> None:
    class BrokenDb(DatabaseClient):
        def ping(self) -> None:
            raise RuntimeError("Connection refused")

    app = create_app(db_client=BrokenDb("sqlite:///:memory:"))
    broken_client = TestClient(app)
    response = broken_client.get("/health")
    assert response.status_code == 503
    assert response.json()["status"] == "error"


def test_create_transfer_success(client: TestClient) -> None:
    response = client.post(
        "/transfers",
        json={"customerId": 1, "recipientId": 1, "amount": 100.0},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["customerId"] == 1
    assert data["recipientId"] == 1
    assert data["amount"] == 100.0
    assert data["fee"] == 3.0
    assert data["total"] == 103.0
    assert data["status"] == "PENDING"
    assert isinstance(data["id"], int)


def test_create_transfer_minimum_fee(client: TestClient) -> None:
    response = client.post(
        "/transfers",
        json={"customerId": 1, "recipientId": 1, "amount": 10.0},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["fee"] == 2.0
    assert data["total"] == 12.0


@pytest.mark.parametrize(
    "payload",
    [
        {"customerId": 1, "recipientId": 1, "amount": 9.99},
        {"customerId": 1, "recipientId": 1, "amount": 1000.01},
        {"customerId": 999, "recipientId": 1, "amount": 100.0},
        {"customerId": 1, "recipientId": 2, "amount": 100.0},  # belongs to customer 2
        {"customerId": 1, "recipientId": 1},  # missing amount
    ],
)
def test_create_transfer_invalid_input_returns_400(client: TestClient, payload: dict) -> None:
    response = client.post("/transfers", json=payload)
    assert response.status_code == 400
    assert "detail" in response.json()


def test_get_transfer_success_and_not_found(client: TestClient) -> None:
    ok_resp = client.get("/transfers/1")
    assert ok_resp.status_code == 200
    assert ok_resp.json()["id"] == 1
    assert ok_resp.json()["status"] == "PAID"

    missing_resp = client.get("/transfers/9999")
    assert missing_resp.status_code == 404


def test_cancel_transfer_success_and_conflict(client: TestClient) -> None:
    # Transfer 2 is PENDING -> cancels cleanly
    cancel_resp = client.patch("/transfers/2/cancel")
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "CANCELLED"

    # Cancelling again returns 409 Conflict
    second_resp = client.patch("/transfers/2/cancel")
    assert second_resp.status_code == 409

    # Transfer 1 is PAID -> 409 Conflict
    paid_resp = client.patch("/transfers/1/cancel")
    assert paid_resp.status_code == 409

    # Missing transfer -> 404
    missing_resp = client.patch("/transfers/9999/cancel")
    assert missing_resp.status_code == 404


def test_list_customer_transfers_newest_first_and_status_filter(client: TestClient) -> None:
    resp = client.get("/customers/1/transfers")
    assert resp.status_code == 200
    items = resp.json()
    assert [item["id"] for item in items] == [2, 1]

    pending_resp = client.get("/customers/1/transfers?status=pending")
    assert pending_resp.status_code == 200
    assert [item["id"] for item in pending_resp.json()] == [2]

    invalid_status = client.get("/customers/1/transfers?status=INVALID")
    assert invalid_status.status_code == 400

    missing_customer = client.get("/customers/999/transfers")
    assert missing_customer.status_code == 404


def test_create_transfer_idempotency_key(client: TestClient) -> None:
    headers = {"Idempotency-Key": "req-abc-123"}
    payload = {"customerId": 1, "recipientId": 1, "amount": 100.0}

    first = client.post("/transfers", json=payload, headers=headers)
    assert first.status_code == 201
    first_id = first.json()["id"]

    # Repeating with same key and payload returns 200 and the same transfer
    replay = client.post("/transfers", json=payload, headers=headers)
    assert replay.status_code == 200
    assert replay.json()["id"] == first_id

    # Reusing key with different amount returns 409 Conflict
    conflict = client.post(
        "/transfers",
        json={"customerId": 1, "recipientId": 1, "amount": 200.0},
        headers=headers,
    )
    assert conflict.status_code == 409


def test_ui_and_customers_endpoint(client: TestClient) -> None:
    ui_resp = client.get("/")
    assert ui_resp.status_code == 200
    assert "Wiremit Transfers" in ui_resp.text

    cust_resp = client.get("/customers")
    assert cust_resp.status_code == 200
    data = cust_resp.json()
    assert len(data) == 2
    assert data[0]["recipients"][0]["fullName"] == "Nyasha Moyo"
