from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class TriageRequest(StrictModel):
    ticket_text: str = Field(min_length=5, max_length=2000)
    customer_tier: Literal["free", "pro", "enterprise"] = "free"


class TriageResponse(StrictModel):
    category: Literal["billing", "technical", "account", "feature_request"]
    priority: Literal["low", "medium", "high", "urgent"]
    summary: str
    suggested_action: str
    confidence: float = Field(ge=0, le=1)


class TelemetryRecord(StrictModel):
    request_id: str
    timestamp: datetime
    endpoint: str
    status: int
    latency_ms: float = Field(ge=0)
    customer_tier: Literal["free", "pro", "enterprise"] | None = None
    prompt_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    total_tokens: int = Field(default=0, ge=0)
    error: str | None = None
