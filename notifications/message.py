"""Формат события, которым обмениваются API и сервис уведомлений."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ClaimEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    event_type: Literal["claim.created", "claim.status_changed"]
    recipient: str = Field(min_length=1, max_length=255)
    claim_id: int = Field(gt=0)
    contract_id: int = Field(gt=0)
    status: str = Field(min_length=1, max_length=255)
    occurred_at: str
