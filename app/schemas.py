from datetime import datetime
from typing import Literal, Optional, Union
from pydantic import BaseModel, ConfigDict, Field


TransferStatus = Literal["PENDING", "PAID", "FAILED", "CANCELLED"]


class CreateTransferRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customerId: int = Field(..., gt=0, description="ID of the sending customer")
    recipientId: int = Field(..., gt=0, description="ID of the saved recipient")
    amount: Union[float, int, str] = Field(..., description="Transfer amount in USD (10.00 to 1000.00)")


class TransferResponse(BaseModel):
    id: int
    customerId: int
    recipientId: int
    amount: float
    fee: float
    total: float
    status: TransferStatus
    createdAt: Union[datetime, str]


class RecipientSummary(BaseModel):
    id: int
    fullName: str
    accountNumber: Optional[str] = None


class CustomerWithRecipients(BaseModel):
    id: int
    fullName: str
    email: str
    recipients: list[RecipientSummary]


class HealthResponse(BaseModel):
    status: str


class ErrorResponse(BaseModel):
    detail: str
