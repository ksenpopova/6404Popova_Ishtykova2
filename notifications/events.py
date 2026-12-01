"""Событие и transactional outbox в той же БД, что и страховая заявка."""

import logging
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Column, DateTime, Integer, JSON, String, select
from sqlalchemy.orm import Session

import models
from database import Base

logger = logging.getLogger("uvicorn.error").getChild("events")


class ClaimEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    event_type: Literal["claim.created", "claim.status_changed"]
    recipient: str = Field(min_length=1, max_length=255)
    claim_id: int = Field(gt=0)
    contract_id: int = Field(gt=0)
    status: str = Field(min_length=1, max_length=255)
    occurred_at: str


class OutboxEvent(Base):
    __tablename__ = "notification_outbox"
    sequence = Column(Integer, primary_key=True)
    event_id = Column(String(32), unique=True, nullable=False)
    routing_key = Column(String(64), nullable=False)
    payload = Column(JSON, nullable=False)
    published_at = Column(DateTime(timezone=True), index=True)


def enqueue_claim_event(db: Session, claim: models.InsuranceClaim, event_type: str):
    contract = claim.contract
    profile = models.UserProfile
    target = (profile.agent_id == contract.agent_id) if event_type == "claim.created" else (
        profile.client_id == contract.client_id
    )
    role = "agent" if event_type == "claim.created" else "client"
    recipients = db.scalars(
        select(models.User.username).join(profile).where(target, profile.role == role)
    ).all()
    for recipient in recipients:
        event = ClaimEvent(
            event_id=uuid4().hex, event_type=event_type, recipient=recipient,
            claim_id=claim.id, contract_id=claim.contract_id,
            status=db.get(models.ClaimStatus, claim.status_id).status_name,
            occurred_at=datetime.now(timezone.utc).isoformat(),
        )
        db.add(OutboxEvent(event_id=event.event_id, routing_key=event.event_type,
                           payload=event.model_dump()))
        logger.info("OUTBOX event=%s type=%s recipient=%s claim=%d",
                    event.event_id, event.event_type, recipient, claim.id)
    if not recipients:
        logger.warning("Нет учётной записи получателя: claim=%d type=%s", claim.id, event_type)
