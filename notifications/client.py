"""Консольный клиент: HTTP login, отдельное WS-соединение, показ и ACK."""

import argparse
import asyncio
import getpass
import os

import httpx
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from notifications.codec import MAX_SIZE, ws_decode, ws_encode


def login(api, username, password):
    response = httpx.post(f"{api.rstrip('/')}/auth/login",
                          data={"username": username, "password": password}, timeout=10)
    response.raise_for_status()
    return response.json()["access_token"]


async def listen(uri, token, no_ack=False):
    async with connect(uri, max_size=MAX_SIZE, compression=None, proxy=None) as websocket:
        await websocket.send(ws_encode({"token": token}))
        print("Подключение:", ws_decode(await websocket.recv()), flush=True)
        async for frame in websocket:
            data = ws_decode(frame)
            print(f"[{data['event_id']}] {data['text']}", flush=True)
            if no_ack:
                print("ACK не отправлен (--no-ack). Отключитесь и подключитесь снова для повтора.", flush=True)
            else:
                await websocket.send(ws_encode({"type": "ack", "event_id": data["event_id"]}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", default="http://127.0.0.1:8000")
    parser.add_argument("--ws", default="ws://127.0.0.1:8765/ws")
    parser.add_argument("--username", required=True)
    parser.add_argument("--no-ack", action="store_true", help="Демонстрация повторной доставки")
    args = parser.parse_args()
    password = os.getenv("NOTIFICATION_PASSWORD") or getpass.getpass("Пароль: ")
    try:
        token = login(args.api, args.username, password)
        asyncio.run(listen(args.ws, token, args.no_ack))
    except KeyboardInterrupt:
        pass
    except (httpx.HTTPError, ConnectionClosed, OSError) as exc:
        raise SystemExit(f"Подключение завершилось: {exc}") from exc


if __name__ == "__main__":
    main()
