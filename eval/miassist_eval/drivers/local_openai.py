"""A local-model driver (ENH-012 O3; M15's "operator's own miServer model" cell, outside the bar).

The agent is a model behind an OpenAI-compatible ``/chat/completions`` endpoint ON THE OPERATOR'S
OWN NETWORK (miServer, or any local server). The harness is the client: it lists the server under
test's tools, offers them to the model as functions, runs every tool call the model asks for
through the MCP client, and answers the model's questions with the goal set's fixed replies.

It spends no paid budget, so it is not a paid driver. It refuses a hosted endpoint by name
(``hosted_endpoint_refused``): the base URL's host must be loopback, a private or link-local
address, or a LAN name (``.local``, ``.lan``, ``.internal``, ``.home.arpa``, or a bare host name).
No key is read: a local endpoint needs none, and a hosted one is refused before any request.
"""

from __future__ import annotations

import ipaddress
import json
import os
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any, ClassVar
from urllib.parse import urlsplit

import httpx

from miassist_eval import classes
from miassist_eval.classes import Refusal
from miassist_eval.drivers.base import ClientInfo, Driver

BASE_URL_ENV = "MIASSIST_EVAL_LOCAL_BASE_URL"
MODEL_ENV = "MIASSIST_EVAL_LOCAL_MODEL"
LAN_SUFFIXES = (".local", ".lan", ".internal", ".home.arpa", ".localhost")
MAX_TURNS = 80
MAX_NUDGES = 3  # fixed "continue" replies after a turn that ends without a tool call
REQUEST_TIMEOUT_S = 600.0

#: ``async (tool, arguments) -> call record``: runs one MCP call and returns what the suite records.
CallTool = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]


def check_local(base_url: str) -> str:
    """The base URL, or ``hosted_endpoint_refused`` when its host is not on the operator's network."""
    parts = urlsplit(base_url)
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or not host:
        raise Refusal(classes.HOSTED_ENDPOINT_REFUSED, f"not an http(s) URL: {base_url!r}")
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        if host == "localhost" or host.endswith(LAN_SUFFIXES) or "." not in host:
            return base_url.rstrip("/")
        raise Refusal(
            classes.HOSTED_ENDPOINT_REFUSED, f"{host} is not a LAN name; only local models run here"
        ) from None
    if addr.is_loopback or addr.is_private or addr.is_link_local:
        return base_url.rstrip("/")
    raise Refusal(classes.HOSTED_ENDPOINT_REFUSED, f"{host} is a public address")


def openai_tools(tools: Sequence[Any]) -> list[dict[str, Any]]:
    """MCP ``tools/list`` entries as OpenAI function tools (name, description, input schema)."""
    out = []
    for t in tools:
        schema = dict(getattr(t, "input_schema", None) or {"type": "object", "properties": {}})
        schema.setdefault("type", "object")
        out.append(
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": getattr(t, "description", None) or "",
                    "parameters": schema,
                },
            }
        )
    return out


def _arguments(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _add_usage(total: dict[str, int], usage: Mapping[str, Any] | None) -> None:
    for mine, theirs in (("input", "prompt_tokens"), ("output", "completion_tokens")):
        if usage and isinstance(usage.get(theirs), int):
            total[mine] = total.get(mine, 0) + int(usage[theirs])


class LocalOpenAIDriver(Driver):
    name: ClassVar[str] = "local_openai"
    paid: ClassVar[bool] = False

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url if base_url is not None else os.environ.get(BASE_URL_ENV, "")
        self.model = model if model is not None else os.environ.get(MODEL_ENV, "")
        self.transport = transport

    def preflight(self, cfg: dict[str, Any]) -> ClientInfo:
        base = cfg.get("base_url", self.base_url)
        model = cfg.get("model", self.model)
        if not base or not model:
            raise Refusal(
                classes.CLIENT_NOT_STARTED, f"set {BASE_URL_ENV} and {MODEL_ENV} (a local model)"
            )
        check_local(str(base))
        return ClientInfo(name=self.name, version="openai-chat-completions", model_requested=model)

    async def drive(
        self,
        phrasing: str,
        tools: Sequence[Any],
        call_tool: CallTool,
        fixed_replies: Mapping[str, str],
        max_turns: int = MAX_TURNS,
    ) -> dict[str, Any]:
        """One conversation. Returns the turns, the final message, token usage and the served model."""
        base = check_local(self.base_url)
        functions = openai_tools(tools)
        messages: list[dict[str, Any]] = [{"role": "user", "content": phrasing}]
        usage: dict[str, int] = {}
        served: str | None = None
        nudges = 0
        final = ""
        turns = 0
        ended = "turn_limit"
        async with httpx.AsyncClient(
            base_url=base, timeout=REQUEST_TIMEOUT_S, transport=self.transport
        ) as http:
            while turns < max_turns:
                turns += 1
                resp = await http.post(
                    "/chat/completions",
                    json={"model": self.model, "messages": messages, "tools": functions},
                )
                if resp.status_code != 200:
                    raise RuntimeError(f"provider answered {resp.status_code}: {resp.text[:200]}")
                body = resp.json()
                served = body.get("model") or served
                _add_usage(usage, body.get("usage"))
                msg = (body.get("choices") or [{}])[0].get("message") or {}
                calls = msg.get("tool_calls") or []
                messages.append(
                    {"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls}
                    if calls
                    else {"role": "assistant", "content": msg.get("content") or ""}
                )
                if not calls:
                    final = msg.get("content") or ""
                    if nudges >= MAX_NUDGES:
                        ended = "stopped"
                        break
                    nudges += 1
                    messages.append({"role": "user", "content": fixed_replies["continue"]})
                    continue
                for call in calls:
                    fn = call.get("function") or {}
                    record = await call_tool(str(fn.get("name")), _arguments(fn.get("arguments")))
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call.get("id", ""),
                            "content": record.get("text", ""),
                        }
                    )
        return {
            "final_message": final,
            "turns": turns,
            "ended": ended,
            "nudges": nudges,
            "usage": usage,
            "model_served": served,
        }
