from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, Literal
from datetime import datetime, timezone


class LogPayload(BaseModel):
    service_name: str = Field(..., min_length=1, max_length=120)
    level: str = Field(..., description="INFO, WARNING, ERROR, CRITICAL")
    message: str = Field(..., min_length=1)
    stack_trace: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class IncidentStatusUpdate(BaseModel):
    status: Literal["Open", "Investigating", "Resolved"]
