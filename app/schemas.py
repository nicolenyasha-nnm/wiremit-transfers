from datetime import datetime
from typing import Literal, Union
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


class HealthResponse(BaseModel):
    status: str


class ErrorResponse(BaseModel):
    detail: str
