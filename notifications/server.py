"""Отдельный Notification Service: AMQP consumer + WebSocket, без Uvicorn."""

import asyncio
import logging
import os
import time
from pathlib import Path

import jwt
from pydantic import ValidationError
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

from notifications.broker import connect, topology
from notifications.codec import MAX_SIZE, decode, ws_decode, ws_encode
from notifications.message import ClaimEvent
from notifications.storage import Inbox

logger = logging.getLogger("notifications")
DEFAULT_INBOX = Path(__file__).resolve().parents[1] / ".local" / "notification_inbox.sqlite3"


def notification(event):
    action = "Создана страховая заявка" if event["event_type"] == "claim.created" else "Изменён статус заявки"
    return {"type": "notification", **event,
            "text": f"{action} №{event['claim_id']}. Статус: {event['status']}."}


async def consume_forever(inbox):
    while True:
        try:
            async with await connect() as connection:
                channel = await connection.channel()
                await channel.set_qos(prefetch_count=10)
                _, queue = await topology(channel)
                logger.info("CONSUME subscribed queue=%s no_ack=False prefetch=10", queue.name)
                async with queue.iterator(exclusive=False) as messages:
                    async for message in messages:
                        try:
                            event = ClaimEvent.model_validate(decode(message.body, message.content_type))
                            if message.routing_key != event.event_type or message.message_id != event.event_id:
                                raise ValueError("Метаданные не совпадают с телом события")
                        except (ValueError, ValidationError, TypeError) as exc:
                            logger.warning("REJECT invalid event (%s) -> dead letter", type(exc).__name__)
                            await message.reject(requeue=False)
                            continue
                        # Ошибка диска выйдет из цикла и закроет connection: unacked вернутся в очередь.
                        inbox.save(event.model_dump())
                        if os.getenv("DEMO_REDELIVERY") == "1":
                            if not message.redelivered:
                                raise RuntimeError("Демонстрация повторной доставки")
                            await asyncio.sleep(10)
                        await message.ack()
                        print(f"[CONSUMER] Сообщение {event.event_id} ПРИНЯТО и ОБРАБОТАНО (ACK отправлен в RabbitMQ)",
                              flush=True)
                        logger.info("CONSUME saved+ACK event=%s recipient=%s redelivered=%s",
                                    event.event_id, event.recipient, message.redelivered)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Consumer недоступен (%s); повтор через 2 с", type(exc).__name__)
            await asyncio.sleep(2)


class NotificationServer:
    def __init__(self, inbox, secret):
        self.inbox = inbox
        self.secret = secret
        self.active_users = set()

    async def handle(self, websocket):
        recipient = None
        registered = False
        try:
            if websocket.request.path != "/ws":
                await websocket.close(1008, "Use /ws")
                return
            auth = ws_decode(await asyncio.wait_for(websocket.recv(), timeout=10))
            payload = jwt.decode(auth.get("token", ""), self.secret, algorithms=["HS256"],
                                 options={"require": ["exp", "sub"]})
            recipient = payload["sub"]
            if not isinstance(recipient, str) or not recipient:
                raise ValueError("Некорректный sub")
            if recipient in self.active_users:
                await websocket.close(1008, "This user already has an active client")
                return
            self.active_users.add(recipient)
            registered = True
            await websocket.send(ws_encode({"type": "ready", "recipient": recipient}))
            logger.info("WS authenticated recipient=%s", recipient)
            # JWT проверен при входе; после exp соединение закрывается.
            async with asyncio.timeout(max(0, payload["exp"] - time.time())):
                while True:
                    event = self.inbox.pending(recipient)
                    if event is None:
                        # recv также позволяет сразу увидеть штатное отключение клиента.
                        try:
                            await asyncio.wait_for(websocket.recv(), timeout=0.5)
                            raise ValueError("Неожиданное сообщение без уведомления")
                        except TimeoutError:
                            continue
                    await websocket.send(ws_encode(notification(event)))
                    logger.info("WS SEND event=%s recipient=%s", event["event_id"], recipient)
                    ack = ws_decode(await asyncio.wait_for(websocket.recv(), timeout=30))
                    if ack.get("type") != "ack" or ack.get("event_id") != event["event_id"]:
                        raise ValueError("Ожидается ACK текущего события")
                    self.inbox.acknowledge(recipient, event["event_id"])
                    logger.info("WS CLIENT_ACK event=%s recipient=%s", event["event_id"], recipient)
        except (jwt.PyJWTError, ValueError, TypeError):
            await websocket.close(1008, "Invalid authentication or message")
        except TimeoutError:
            await websocket.close(1008, "Authentication, ACK timeout or expired token")
        except ConnectionClosed:
            pass
        finally:
            if registered:
                self.active_users.discard(recipient)
                logger.info("WS disconnected recipient=%s; pending messages preserved", recipient)


async def serve_notifications():
    secret = os.getenv("JWT_SECRET_KEY")
    if not secret:
        raise SystemExit("Задайте JWT_SECRET_KEY одинаковым для API и Notification Service")
    inbox = Inbox(os.getenv("NOTIFICATION_INBOX", str(DEFAULT_INBOX)))
    server = NotificationServer(inbox, secret)
    host = os.getenv("NOTIFICATION_HOST", "127.0.0.1")
    port = int(os.getenv("NOTIFICATION_PORT", "8765"))
    consumer = asyncio.create_task(consume_forever(inbox))
    try:
        async with serve(server.handle, host, port, max_size=MAX_SIZE, compression=None,
                         ping_interval=20, ping_timeout=20):
            logger.info("Notification Service pid=%d ws://%s:%d/ws inbox=%s", os.getpid(), host, port, inbox.path)
            await asyncio.Future()
    finally:
        consumer.cancel()
        await asyncio.gather(consumer, return_exceptions=True)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        asyncio.run(serve_notifications())
    except KeyboardInterrupt:
        pass
