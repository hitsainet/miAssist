"""No registered route takes an upload body (A14: no uploads): a multipart form, or a raw file as
``application/octet-stream`` (miServer's ``PUT /api/probes/{probe_id}/weights``, 055, since
answers revision 30: the probe weights file, the operator's or miWorkbench's to send)."""

from __future__ import annotations

import json
from pathlib import Path

from miassist.adapters.routes import ROUTES

OPENAPI = Path(__file__).resolve().parents[1] / "fixtures" / "openapi"
UPLOADS = ("multipart", "application/octet-stream")


def rows(app: str) -> list[dict[str, object]]:
    found: list[dict[str, object]] = json.loads((OPENAPI / f"{app}.index.json").read_text())[
        "routes"
    ]
    return found


def test_index_holds_upload_routes() -> None:
    for kind in UPLOADS:
        hits = [
            (app, r["method"], r["path"])
            for app in ("miworkbench", "miserver", "midataworks", "miforge")
            for r in rows(app)
            if any(kind in c for c in r["content_types"])  # type: ignore[attr-defined]
        ]
        assert hits, f"the index has no {kind} route: this guard would be vacuous for it"


def test_no_registered_route_takes_an_upload() -> None:
    for app in ("miworkbench", "miserver", "midataworks", "miforge"):
        by_key = {(r["method"], r["path"]): r for r in rows(app)}
        for route in ROUTES.for_app(app):
            content = by_key[(route.method, route.path)]["content_types"]
            assert not any(k in c for c in content for k in UPLOADS), route.id  # type: ignore[attr-defined]
