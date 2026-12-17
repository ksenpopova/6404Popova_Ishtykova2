"""Фоновая доставка outbox. HTTP-обработчик не ждёт доступности RabbitMQ."""

import asyncio
import logging
from datetime import datetime, timezone

import aio_pika
from sqlalchemy import select

from database import SessionLocal
from notifications.broker import connect, topology
from notifications.codec import encode
from notifications.events import OutboxEvent

logger = logging.getLogger("uvicorn.error").getChild("publisher")


def pending_events():
    with SessionLocal() as db:
        rows = db.scalars(select(OutboxEvent).where(OutboxEvent.published_at.is_(None))
                          .order_by(OutboxEvent.sequence).limit(50)).all()
        return [(row.event_id, row.routing_key, row.payload) for row in rows]


def mark_published(event_id):
    with SessionLocal() as db:
        row = db.scalar(select(OutboxEvent).where(OutboxEvent.event_id == event_id))
        row.published_at = datetime.now(timezone.utc)
        db.commit()


async def publish_forever():
    while True:
        try:
            async with await connect() as connection:
                channel = await connection.channel(publisher_confirms=True, on_return_raises=True)
                exchange, _ = await topology(channel)
                while True:
                    for event_id, routing_key, payload in await asyncio.to_thread(pending_events):
                        body, content_type = encode(payload)
                        await exchange.publish(
                            aio_pika.Message(
                                body=body, content_type=content_type, message_id=event_id,
                                type=routing_key, delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                            ), routing_key=routing_key, mandatory=True, timeout=5,
                        )
                        print(f"[PUBLISHER] RabbitMQ ПРИНЯЛ сообщение {event_id} ",flush=True)
                        # При сбое между confirm и этой записью возможен повтор с тем же event_id.
                        await asyncio.to_thread(mark_published, event_id)
                        logger.info("PUBLISH confirmed event=%s key=%s format=%s bytes=%d",
                                    event_id, routing_key, content_type, len(body))
                    await asyncio.sleep(0.5)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("RabbitMQ/outbox недоступен (%s); повтор через 2 с", type(exc).__name__)
            await asyncio.sleep(2)
