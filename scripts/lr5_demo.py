"""Проверка ЛР5 через HTTP и WebSocket. Запускать внутри api."""
import json
import os
import secrets
from datetime import date

import httpx
from websockets.sync.client import connect

API = os.getenv("DEMO_API", "http://127.0.0.1:8000")
WS = os.getenv("DEMO_WS", "ws://notifications:8765/ws")


def register(http, role, username, **fields):
    credentials = {"username": username, "password": secrets.token_hex(16)}
    http.post("/auth/register", json={**credentials, "role": role, **fields}).raise_for_status()
    token = http.post("/auth/login", data=credentials).raise_for_status().json()["access_token"]
    http.headers["Authorization"] = f"Bearer {token}"
    print("Вход:", username)
    return token


def receive(username, token, event_type, claim):
    with connect(WS, proxy=None, open_timeout=5) as ws:
        ws.send(json.dumps({"token": token}))
        ready = json.loads(ws.recv(timeout=5))
        if ready != {"type": "ready", "recipient": username}:
            raise RuntimeError(ready)
        event = json.loads(ws.recv(timeout=25))
        if (event["recipient"], event["event_type"], event["claim_id"], event["status"]) != (
            username, event_type, claim["id"], claim["status"]["status_name"]
        ):
            raise RuntimeError(event)
        print(username, event_type, event["event_id"], event["text"])
        ws.send(json.dumps({"type": "ack", "event_id": event["event_id"]}))


def demo(agent, client):
    tag = secrets.token_hex(5)
    seller, buyer = f"agent_{tag}", f"client_{tag}"
    agent_token = register(agent, "agent", seller, agent_code=os.environ["AGENT_REGISTRATION_CODE"],
                           agent={"full_name": seller, "position": "Агент", "department": "ЛР5"})
    client_token = register(client, "client", buyer, client={
        "full_name": buyer, "date_of_birth": "1995-03-12", "passport_info": tag, "contact_phone": "12345"
    })
    agents = agent.get("/agents/", params={"limit": 100000}).raise_for_status().json()
    agent_id = next(a["id"] for a in agents if a["full_name"] == seller)
    client_id = client.get("/clients/").raise_for_status().json()[0]["id"]

    def product(name):
        return agent.post("/products/", json={
            "name": name, "type_of_insurance": f"Авто {tag}", "basic_tariff": 1.5
        }).raise_for_status().json()["id"]

    base, extra = product("Обычный"), product("Расширенный")
    contract = agent.post("/contracts/", json={
        "client_id": client_id, "agent_id": agent_id, "product_id": base,
        "contract_date": date.today().isoformat(), "insurance_sum": 500000
    }).raise_for_status().json()
    result = client.get(f"/clients/{client_id}/recommendations").raise_for_status().json()
    if not result["items"] or result["items"][0]["product_id"] != extra:
        raise RuntimeError(result)
    print("gRPC: клиент", client_id, "договор", contract["id"], "рекомендация", result["items"][0])

    claim = client.post("/claims/", json={
        "contract_id": contract["id"], "description": f"ЛР5 {tag}", "amount_of_damage": 15000
    }).raise_for_status().json()
    receive(seller, agent_token, "claim.created", claim)
    statuses = agent.get("/claims/statuses").raise_for_status().json()
    name = "На рассмотрении"
    status = next((s for s in statuses if s["status_name"] == name), None)
    if not status:
        status = agent.post("/claims/statuses", json={"status_name": name}).raise_for_status().json()
    updated = agent.patch(f"/claims/{claim['id']}", json={"status_id": status["id"]}).raise_for_status().json()
    receive(buyer, client_token, "claim.status_changed", updated)
    print("ЛР5 OK. Для проверки тома запомните ID заявки:", claim["id"])


if __name__ == "__main__":
    with httpx.Client(base_url=API, trust_env=False) as agent_http, httpx.Client(
        base_url=API, trust_env=False
    ) as client_http:
        demo(agent_http, client_http)
