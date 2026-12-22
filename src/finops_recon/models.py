from datetime import UTC, date, datetime
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, Field


class SourceType(str, Enum):
    BANK = "bank"
    PROCESSOR = "processor"

class MatchStatus(str, Enum):
    AUTO_MATCHED = "auto_matched"
    NEEDS_REVIEW = "needs_review"
    APPROVED = "approved"
    REJECTED = "rejected"

class TransactionEvent(BaseModel):
    external_id: str = Field(..., min_length=1)
    source: SourceType
    posted_date: date
    amount: Decimal
    fee: Decimal = Decimal("0.00")
    description: str = ""

class MatchResult(BaseModel):
    match_id: str
    bank_event_id: str | None = None
    processor_event_id: str | None = None
    amount_diff: Decimal
    confidence: Decimal
    status: MatchStatus
    reason: str

class AuditEntry(BaseModel):
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    action: str
    target_id: str
    actor: str
    detail: str
