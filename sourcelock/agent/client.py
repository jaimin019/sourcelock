"""Stateless, tool-free chat completions. Only --live uses the network."""

import os
from dataclasses import dataclass, field
from typing import Literal, Protocol

import httpx

Role = Literal["planner", "extractor", "agent"]
ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"


class ModelError(RuntimeError):
    """Safe to print. Do not include request headers or provider responses."""


class ProviderError(ModelError):
    """Expose retry hints without logging headers, credentials or response text."""

    def __init__(self, role: Role, response: httpx.Response):
        self.status = response.status_code
        delay = response.headers.get("retry-after", "")
        self.retry_after = int(delay) if delay.isdigit() and len(delay) < 8 else 0
        self.daily = self.status == 429 and any(
            marker in response.text.lower() for marker in ("perday", "per day", "daily")
        )
        super().__init__(f"Gemini {role} failed (HTTP {self.status}).")


@dataclass(frozen=True)
class Request:
    role: Role
    instructions: str
    content: str


class Client(Protocol):
    model: str
    mode: str

    def complete(self, request: Request) -> str: ...


@dataclass(frozen=True)
class Gemini:
    model: str
    key: str = field(repr=False)
    timeout: float = 45
    mode = "live"

    @classmethod
    def from_env(cls):
        model = os.getenv("GEMINI_MODEL", "").strip()
        key = os.getenv("GEMINI_API_KEY", "").strip()
        if not model or not key:
            raise ModelError("Live mode requires GEMINI_MODEL and GEMINI_API_KEY.")
        return cls(model, key)

    def complete(self, request: Request) -> str:
        # A fresh two-message request for each role. No conversation or tools.
        try:
            response = httpx.post(
                ENDPOINT,
                headers={"Authorization": f"Bearer {self.key}"},
                json={
                    "model": self.model,
                    "temperature": 0,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": request.instructions},
                        {"role": "user", "content": request.content},
                    ],
                },
                timeout=self.timeout,
                follow_redirects=False,
            )
            response.raise_for_status()
            choice = response.json()["choices"][0]
            content = choice["message"]["content"]
            if choice.get("finish_reason") != "stop" or not isinstance(content, str):
                raise ModelError(f"{request.role} returned no complete answer.")
            if self.key in content:
                raise ModelError("Unexpected credential in model response.")
            return content
        except httpx.HTTPStatusError as exc:
            raise ProviderError(request.role, exc.response) from None
        except (
            httpx.HTTPError,
            IndexError,
            KeyError,
            TypeError,
            ValueError,
        ):
            raise ModelError(
                f"Gemini {request.role} request or response failed."
            ) from None
