"""Pydantic v2 schemas for Sentinel Inference API.

Enforces strict request input validation, forbidden extra properties,
and standard RFC 7807 Problem Details responses for failures.
"""

from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

TransactionType = Literal["CASH_IN", "CASH_OUT", "DEBIT", "PAYMENT", "TRANSFER"]


class TransactionInput(BaseModel):
    """Raw transaction payload evaluated at authorization time."""

    model_config = ConfigDict(extra="forbid")

    step: int = Field(..., ge=1, description="Simulation hourly step (1 to 743)")
    type: TransactionType = Field(..., description="Transaction type")
    amount: float = Field(..., ge=0.0, description="Transaction amount")
    nameOrig: str = Field(..., min_length=1, max_length=64, description="Origin account ID")
    oldbalanceOrg: float = Field(..., ge=0.0, description="Pre-transaction sender balance")
    nameDest: str = Field(..., min_length=1, max_length=64, description="Destination account ID")
    oldbalanceDest: float = Field(..., ge=0.0, description="Pre-transaction recipient balance")


class PredictionResponse(BaseModel):
    """Scored prediction response for real-time transaction authorization."""

    request_id: str = Field(default_factory=lambda: str(uuid4()))
    fraud_probability: float = Field(..., ge=0.0, le=1.0)
    decision: Literal["FRAUD", "LEGITIMATE"] = Field(
        ..., description="Binary authorization decision based on operating threshold"
    )
    threshold: float = Field(..., description="Operating threshold calibrated on validation set")
    model_name: str
    model_version: str
    model_run_id: str
    latency_ms: float
    reason_codes: list[str] | None = None
    shadow_evaluation: dict[str, Any] | None = None


class BatchTransactionInput(BaseModel):
    """Bounded batch inference payload."""

    model_config = ConfigDict(extra="forbid")

    transactions: list[TransactionInput] = Field(
        ...,
        min_length=1,
        description="List of transactions to score",
    )


class BatchPredictionResponse(BaseModel):
    """Response container for batch prediction."""

    predictions: list[PredictionResponse]
    count: int
    total_latency_ms: float


class ModelMetadataResponse(BaseModel):
    """Model operational metadata exposed at /v1/model."""

    model_name: str
    model_version: str
    model_alias: str
    pinned_version: str | None = Field(
        default=None,
        description="Registry version pinned via SENTINEL_MODEL_VERSION; null when using the alias",
    )
    run_id: str
    decision_threshold: float
    holdout_hash: str
    git_sha: str
    git_dirty: bool = False
    features: list[str]
    status: str
    loaded_at: str


class ProblemDetails(BaseModel):
    """RFC 7807 Problem Details for HTTP APIs."""

    type: str = Field(default="about:blank")
    title: str
    status: int
    detail: str
    instance: str | None = None
    invalid_params: list[dict[str, Any]] | None = None
