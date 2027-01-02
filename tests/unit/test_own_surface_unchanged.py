"""miAssist's own MCP surface keeps its personal-link scheme and asks no client for approval (007
FTDD §2.3; ENH-015 D7, decision ENH015-D7-VOID, 2026-12-01).

ENH-015 puts OAuth client approval on miWorkbench's, miDataworks' and miForge's MCP servers. A
client meets a 401 with ``WWW-Authenticate`` there and starts the flow. miAssist's endpoint stays
open (M11, ADR-005): neither surface answers 401 or ``WWW-Authenticate``, and miAssist publishes no
OAuth metadata, so no client starts a flow against an authorization server miAssist does not run.
"""

from __future__ import annotations

import pytest

from tests.support.app_factory import client, mcp_post

KEY = "abcdefghijklmnopqrstuvwxyz"
SURFACES = ("/mcp", f"/p/{KEY}/mcp")
METADATA = (
    "/.well-known/oauth-protected-resource",
    "/.well-known/oauth-protected-resource/mcp",
    "/.well-known/oauth-authorization-server",
    "/.well-known/openid-configuration",
    "/register",
    "/authorize",
    "/token",
)


@pytest.mark.parametrize("path", SURFACES)
@pytest.mark.parametrize("auth", [None, "Bearer not-a-real-token"])
def test_surface_answers_without_a_credential_or_a_challenge(path: str, auth: str | None) -> None:
    headers = {"Authorization": auth} if auth else None
    with client() as test_client:
        response = mcp_post(test_client, path, "tools/list", headers=headers)
    assert response.status_code == 200, response.text[:200]
    assert "www-authenticate" not in {k.lower() for k in response.headers}
    assert response.json()["result"]["tools"], "the same tools, with or without a header"


@pytest.mark.parametrize("path", METADATA)
def test_no_oauth_metadata_or_endpoints(path: str) -> None:
    with client() as test_client:
        get = test_client.get(path)
        post = test_client.post(path, data={})
    for response in (get, post):
        assert response.status_code in (404, 405), (path, response.status_code)
        assert "www-authenticate" not in {k.lower() for k in response.headers}
