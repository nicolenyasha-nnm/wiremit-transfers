from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse

from app.db import DatabaseClient, VALID_STATUSES, init_sqlite_schema, seed_sqlite_sample_data
from app.fees import calculate_fee_and_total
from app.schemas import (
    CreateTransferRequest,
    CustomerWithRecipients,
    HealthResponse,
    RecipientSummary,
    TransferResponse,
)

STATIC_INDEX = Path(__file__).resolve().parent / "static" / "index.html"


def get_db() -> DatabaseClient:
    return DatabaseClient()


def _row_to_transfer(row: dict) -> TransferResponse:
    return TransferResponse(
        id=row["id"],
        customerId=row["customer_id"],
        recipientId=row["recipient_id"],
        amount=round(float(row["amount"]), 2),
        fee=round(float(row["fee"]), 2),
        total=round(float(row["total"]), 2),
        status=row["status"],
        createdAt=row["created_at"],
    )


def create_app(db_client: Optional[DatabaseClient] = None) -> FastAPI:
    app = FastAPI(
        title="Wiremit Transfers API",
        version="1.0.0",
        description="First version of Wiremit's USD transfers service.",
    )

    if db_client is not None:
        app.dependency_overrides[get_db] = lambda: db_client
    else:
        default_db = DatabaseClient()
        if default_db.is_sqlite:
            init_sqlite_schema(default_db.database_url)
            seed_sqlite_sample_data(default_db.database_url)

    @app.get("/", include_in_schema=False)
    def serve_ui() -> FileResponse:
        return FileResponse(STATIC_INDEX)

    @app.get("/customers", response_model=list[CustomerWithRecipients])
    def list_customers(db: DatabaseClient = Depends(get_db)) -> list[CustomerWithRecipients]:
        with db.connection() as conn:
            customers = db.fetch_all(conn, "SELECT id, full_name, email FROM customers ORDER BY id ASC")
            recipients = db.fetch_all(
                conn,
                "SELECT id, customer_id, full_name, account_number FROM recipients ORDER BY id ASC",
            )

        by_customer: dict[int, list[RecipientSummary]] = {}
        for r in recipients:
            by_customer.setdefault(r["customer_id"], []).append(
                RecipientSummary(
                    id=r["id"],
                    fullName=r["full_name"],
                    accountNumber=r["account_number"],
                )
            )

        return [
            CustomerWithRecipients(
                id=c["id"],
                fullName=c["full_name"],
                email=c["email"],
                recipients=by_customer.get(c["id"], []),
            )
            for c in customers
        ]

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = exc.errors()
        first = errors[0] if errors else {}
        loc = ".".join(str(part) for part in first.get("loc", []) if part != "body")
        msg = first.get("msg", "Invalid request payload.")
        detail = f"{loc}: {msg}" if loc else msg
        return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content={"detail": detail})

    @app.get("/health", response_model=HealthResponse)
    def health_check(db: DatabaseClient = Depends(get_db)) -> HealthResponse | JSONResponse:
        try:
            db.ping()
            return HealthResponse(status="ok")
        except Exception:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"status": "error", "detail": "Database connection failed."},
            )

    @app.post("/transfers", response_model=TransferResponse, status_code=status.HTTP_201_CREATED)
    def create_transfer(
        payload: CreateTransferRequest,
        idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
        db: DatabaseClient = Depends(get_db),
    ) -> TransferResponse | JSONResponse:
        try:
            normalized_amount, fee, total = calculate_fee_and_total(payload.amount)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        cleaned_key = idempotency_key.strip() if idempotency_key else None
        if cleaned_key == "":
            cleaned_key = None

        with db.connection() as conn:
            if cleaned_key is not None:
                existing = db.fetch_one(
                    conn,
                    "SELECT * FROM transfers WHERE idempotency_key = %s",
                    (cleaned_key,),
                )
                if existing is not None:
                    same_request = (
                        existing["customer_id"] == payload.customerId
                        and existing["recipient_id"] == payload.recipientId
                        and round(float(existing["amount"]), 2) == round(float(normalized_amount), 2)
                    )
                    if not same_request:
                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail="Idempotency-Key already used with different transfer parameters.",
                        )
                    return JSONResponse(
                        status_code=status.HTTP_200_OK,
                        content=_row_to_transfer(existing).model_dump(mode="json"),
                    )

            customer = db.fetch_one(
                conn,
                "SELECT id FROM customers WHERE id = %s",
                (payload.customerId,),
            )
            if customer is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Customer {payload.customerId} does not exist.",
                )

            recipient = db.fetch_one(
                conn,
                "SELECT id, customer_id FROM recipients WHERE id = %s",
                (payload.recipientId,),
            )
            if recipient is None or recipient["customer_id"] != payload.customerId:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Recipient {payload.recipientId} does not exist or does not belong "
                        f"to customer {payload.customerId}."
                    ),
                )

            row = db.insert_returning_id(
                conn,
                """
                INSERT INTO transfers (customer_id, recipient_id, amount, fee, total, status, idempotency_key)
                VALUES (%s, %s, %s, %s, %s, 'PENDING', %s)
                RETURNING *
                """,
                (
                    payload.customerId,
                    payload.recipientId,
                    float(normalized_amount),
                    float(fee),
                    float(total),
                    cleaned_key,
                ),
            )

        return _row_to_transfer(row)

    @app.get("/transfers/{transfer_id}", response_model=TransferResponse)
    def get_transfer(transfer_id: int, db: DatabaseClient = Depends(get_db)) -> TransferResponse:
        with db.connection() as conn:
            row = db.fetch_one(conn, "SELECT * FROM transfers WHERE id = %s", (transfer_id,))

        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Transfer {transfer_id} not found.",
            )
        return _row_to_transfer(row)

    @app.patch("/transfers/{transfer_id}/cancel", response_model=TransferResponse)
    def cancel_transfer(transfer_id: int, db: DatabaseClient = Depends(get_db)) -> TransferResponse:
        with db.connection() as conn:
            row = db.fetch_one(conn, "SELECT * FROM transfers WHERE id = %s", (transfer_id,))
            if row is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Transfer {transfer_id} not found.",
                )

            if row["status"] != "PENDING":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Cannot cancel transfer with status {row['status']}; only PENDING transfers can be cancelled.",
                )

            db.execute(
                conn,
                "UPDATE transfers SET status = 'CANCELLED' WHERE id = %s",
                (transfer_id,),
            )
            updated = db.fetch_one(conn, "SELECT * FROM transfers WHERE id = %s", (transfer_id,))

        return _row_to_transfer(updated)

    @app.get("/customers/{customer_id}/transfers", response_model=list[TransferResponse])
    def list_customer_transfers(
        customer_id: int,
        status_filter: Optional[str] = Query(default=None, alias="status"),
        db: DatabaseClient = Depends(get_db),
    ) -> list[TransferResponse]:
        normalized_status: Optional[str] = None
        if status_filter is not None:
            normalized_status = status_filter.strip().upper()
            if normalized_status not in VALID_STATUSES:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid status '{status_filter}'. Must be one of: {', '.join(VALID_STATUSES)}.",
                )

        with db.connection() as conn:
            customer = db.fetch_one(conn, "SELECT id FROM customers WHERE id = %s", (customer_id,))
            if customer is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Customer {customer_id} not found.",
                )

            if normalized_status is not None:
                rows = db.fetch_all(
                    conn,
                    """
                    SELECT * FROM transfers
                    WHERE customer_id = %s AND status = %s
                    ORDER BY created_at DESC, id DESC
                    """,
                    (customer_id, normalized_status),
                )
            else:
                rows = db.fetch_all(
                    conn,
                    """
                    SELECT * FROM transfers
                    WHERE customer_id = %s
                    ORDER BY created_at DESC, id DESC
                    """,
                    (customer_id,),
                )

        return [_row_to_transfer(row) for row in rows]

    return app


app = create_app()
