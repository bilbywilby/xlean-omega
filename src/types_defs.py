from __future__ import annotations
from dataclasses import dataclass
from typing import TypedDict, Literal


class RequestDTO(TypedDict):
    user_id: str
    payload: dict


@dataclass(frozen=True)
class Response:
    status: Literal["ok", "error"]
    data: dict | None = None
    error_msg: str | None = None
