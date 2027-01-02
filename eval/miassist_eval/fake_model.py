"""A fake OpenAI-compatible model for the local-model driver's dry runs (ENH-012 O3).

It is not a model: it replays a fixed list of tool calls, one per turn, then answers in text. It
lets the whole chain (driver, server under test, replay, tap, scoring) run end to end with no GPU,
no key and no spend. Every request it receives is kept in ``requests`` so a test can read the
payload the driver sent.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

MODEL_ID = "fake-local-model"


@dataclass
class FakeModel:
    script: Sequence[tuple[str, dict[str, Any]]]
    final: str = "Done: the version is built, checked and published."
    requests: list[dict[str, Any]] = field(default_factory=list)

    def app(self) -> Starlette:
        async def chat(request: Request) -> JSONResponse:
            body = await request.json()
            self.requests.append(body)
            done = sum(1 for m in body.get("messages", []) if m.get("role") == "tool")
            if done < len(self.script):
                name, args = self.script[done]
                message: dict[str, Any] = {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "id": f"call-{done}",
                            "type": "function",
                            "function": {"name": name, "arguments": json.dumps(args)},
                        }
                    ],
                }
            else:
                message = {"role": "assistant", "content": self.final}
            return JSONResponse(
                {
                    "model": MODEL_ID,
                    "choices": [{"index": 0, "message": message}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 20},
                }
            )

        return Starlette(routes=[Route("/v1/chat/completions", chat, methods=["POST"])])
