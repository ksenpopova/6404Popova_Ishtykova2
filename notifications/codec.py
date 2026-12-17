"""Один кодек для AMQP и WebSocket; pickle не требует промежуточного JSON."""

import io
import json
import os
import pickle

MAX_SIZE = 64 * 1024
CONTENT_TYPES = {"pickle": "application/x-python-pickle", "json": "application/json"}


class DataUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        # Сетевые сообщения содержат только обычные dict/list/str/int и т.п.
        raise pickle.UnpicklingError("Загрузка классов и функций запрещена")


def encode(data: dict, format_name: str | None = None) -> tuple[bytes, str]:
    format_name = format_name or os.getenv("NOTIFICATION_FORMAT", "pickle")
    if format_name == "pickle":
        body = pickle.dumps(data, protocol=4)
    elif format_name == "json":
        body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
    else:
        raise ValueError("NOTIFICATION_FORMAT должен быть pickle или json")
    if len(body) > MAX_SIZE:
        raise ValueError("Сообщение больше 64 КиБ")
    return body, CONTENT_TYPES[format_name]


def decode(body: bytes, content_type: str) -> dict:
    if len(body) > MAX_SIZE:
        raise ValueError("Сообщение больше 64 КиБ")
    try:
        if content_type == CONTENT_TYPES["pickle"]:
            data = DataUnpickler(io.BytesIO(body)).load()
        elif content_type == CONTENT_TYPES["json"]:
            data = json.loads(body)
        else:
            raise ValueError("Неизвестный content_type")
    except (pickle.UnpicklingError, EOFError, UnicodeError, RecursionError) as exc:
        raise ValueError("Повреждённое сообщение") from exc
    if not isinstance(data, dict):
        raise ValueError("Ожидается словарь")
    return data


def ws_encode(data: dict) -> bytes | str:
    body, content_type = encode(data)
    return body.decode("utf-8") if content_type == CONTENT_TYPES["json"] else body


def ws_decode(frame: bytes | str) -> dict:
    if isinstance(frame, str):
        return decode(frame.encode("utf-8"), CONTENT_TYPES["json"])
    return decode(frame, CONTENT_TYPES["pickle"])
