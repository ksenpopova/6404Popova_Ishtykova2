"""Одинаковая топология объявляется и издателем, и потребителем."""

import os

import aio_pika

EXCHANGE = "insurance.events"
QUEUE = "insurance.notifications"
DEAD_EXCHANGE = "insurance.dead"
DEAD_QUEUE = "insurance.notifications.dead"


async def connect():
    return await aio_pika.connect_robust(
        os.getenv("RABBITMQ_URL", "amqp://guest:guest@127.0.0.1:5672/"),
        timeout=5, reconnect_interval=2,
    )


async def topology(channel):
    dead_exchange = await channel.declare_exchange(
        DEAD_EXCHANGE, aio_pika.ExchangeType.FANOUT, durable=True,
    )
    dead_queue = await channel.declare_queue(DEAD_QUEUE, durable=True, auto_delete=False)
    await dead_queue.bind(dead_exchange)
    exchange = await channel.declare_exchange(EXCHANGE, aio_pika.ExchangeType.TOPIC, durable=True)
    queue = await channel.declare_queue(
        QUEUE, durable=True, exclusive=False, auto_delete=False,
        arguments={"x-dead-letter-exchange": DEAD_EXCHANGE, "x-queue-type": "classic"},
    )
    await queue.bind(exchange, routing_key="claim.*")
    return exchange, queue
