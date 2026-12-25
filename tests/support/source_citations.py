"""The sibling code and contract citations in ``src/miassist`` (2026-11-26; ENH-013 006 follow-up).

``src/`` comments cite sibling facts two ways: a code line (``path.py:N`` or ``path.py:N-M``), or a
pointer into a sibling's published answer contract (``docs/schemas/<app>-answers-v1.json#/...``).
``tests/contract/test_source_citations.py`` finds every one in the source text and requires each code
citation to be classified here by app; ``tests/cross_repo/test_miserver_citations_live.py`` then
proves every miServer citation still says what it claims at miAssist's miServer pin
(``tests/fixtures/openapi/miserver.json``'s ``commit``):
- a code citation's lines exist and hold its ``anchor`` text;
- a contract pointer resolves in miServer's contract.
``tests/cross_repo/test_sibling_citations_live.py`` does the same for the other three apps'
code citations (``SIBLING_LINES``, train M-3 review, 2026-11-29).

A field the contract types is cited by its pointer, not a line (a line drifts; the contract is
re-vendored and pinned). A code fact the contract does not carry (a raise site, a payload rule, a
field the contract leaves open) keeps a line citation, and is held to its anchor.
"""

from __future__ import annotations

from typing import Final

#: Every code citation found in ``src/miassist`` (``(src file, cited path)``) and its app. miServer's
#: are resolved by ``MISERVER_LINES``, the other apps' by ``SIBLING_LINES``.
CITED: Final[dict[tuple[str, str], str]] = {
    ("adapters/dataset.py", "versions.py"): "midataworks",
    ("adapters/midataworks.py", "version_finalize.py"): "midataworks",
    ("adapters/midataworks.py", "lineage_service.py"): "midataworks",
    ("adapters/miworkbench.py", "api/v1/endpoints/mcp_approvals.py"): "miworkbench",
    ("playbooks/_shared/pending.py", "core/agent_origin.py"): "midataworks",
    ("playbooks/_shared/pending.py", "mcp_approvals.py"): "miworkbench",
    ("playbooks/_shared/pending.py", "approval_gate.py"): "miserver",
    ("playbooks/dataset/flow.py", "schemas/publishing.py"): "midataworks",
    ("playbooks/dataset/recipe.py", "models/dataset.py"): "midataworks",
    ("playbooks/dataset/recipe.py", "services/build_plan_service.py"): "midataworks",
    ("playbooks/dataset/status.py", "publishing.py"): "midataworks",
    ("playbooks/dataset/tools.py", "schemas/publishing.py"): "midataworks",
    ("playbooks/detector_probe/actions.py", "schemas/dataset.py"): "miworkbench",
    ("playbooks/detector_probe/actions.py", "schemas/model.py"): "miworkbench",
    ("playbooks/detector_probe/actions.py", "send_service.py"): "midataworks",
    ("playbooks/detector_probe/actions.py", "services/probe_service.py"): "miserver",
    ("playbooks/detector_probe/actions.py", "core/errors.py"): "miserver",
    ("playbooks/detector_probe/defaults.py", "schemas/probe_monitor.py"): "miworkbench",
    ("playbooks/detector_probe/defaults.py", "probe_monitors.py"): "miworkbench",
    ("playbooks/detector_probe/defaults.py", "services/eval_sample_size.py"): "miworkbench",
    ("playbooks/detector_probe/flow.py", "models/detector_send.py"): "midataworks",
    ("playbooks/steering/actions.py", "schemas/steering.py"): "miworkbench",
    ("playbooks/steering/actions.py", "cluster_hub_service.py"): "miserver",
    ("playbooks/steering/actions.py", "cluster_service.py"): "miserver",
    ("playbooks/steering/actions.py", "circuit_service.py"): "miserver",
    ("playbooks/steering/actions.py", "core/errors.py"): "miserver",
    ("playbooks/steering/actions.py", "approval_gate.py"): "miserver",
    ("playbooks/steering/actions.py", "schemas/openai.py"): "miserver",
    ("server/build.py", "miForge/backend/src/mcp_server/server.py"): "miforge",
}

#: Each miServer code citation (as written, ``path:lines``): its file in miServer's tree and text
#: that must appear in the cited lines at the pin.
MISERVER_LINES: Final[dict[str, tuple[str, str]]] = {
    "approval_gate.py:260-271": ("miserver/api/approval_gate.py", 'return ("agent:" + name)'),
    "approval_gate.py:623-635": (
        "miserver/api/approval_gate.py",
        "payload={n: jsonable_encoder(v)",
    ),
    "services/probe_service.py:299-313": (
        "miserver/services/probe_service.py",
        '"code": "NAME_CONFLICT"',
    ),
    "core/errors.py:688-692": ("miserver/core/errors.py", 'code = "VALIDATION_ERROR"'),
    "cluster_hub_service.py:315-316": (
        "miserver/services/cluster_hub_service.py",
        'hub_ref = {"repo_id": repo_id',
    ),
    "cluster_service.py:451-455": (
        "miserver/services/cluster_service.py",
        "A profile named '{name}' already exists",
    ),
    "circuit_service.py:1846-1850": (
        "miserver/services/circuit_service.py",
        "A circuit named '{name}' already exists",
    ),
    "cluster_service.py:131": ("miserver/services/cluster_service.py", "definition.model.hf_id"),
    "schemas/openai.py:230-238": (
        "miserver/api/schemas/openai.py",
        "`features: []` means EXPLICITLY UNSTEERED",
    ),
}

#: Each miWorkbench, miDataworks and miForge code citation (as written, ``path:lines``): its app, its
#: file in that app's tree, text that must appear in the cited lines, and the commit it is read at
#: (``None``: the commit miAssist's snapshot of that app is pinned at). Checked by
#: ``tests/cross_repo/test_sibling_citations_live.py`` (train M-3 review, 2026-11-29: unchecked, eight
#: of these had drifted and three named commits on no producer's ``origin/main``). An anchor that is
#: a value miAssist restates (a pattern, a bound) holds the value too.
SIBLING_LINES: Final[dict[str, tuple[str, str, str, str | None]]] = {
    "api/v1/endpoints/mcp_approvals.py:701": (
        "miworkbench",
        "backend/src/api/v1/endpoints/mcp_approvals.py",
        'raise HTTPException(409, {"status": approval.status, "reason": approval.reason})',
        "45e87ef5d",
    ),
    "mcp_approvals.py:333-340": (
        "miworkbench",
        "backend/src/api/v1/endpoints/mcp_approvals.py",
        "return raw.strip()[:REQUESTED_BY_MAX]",
        None,
    ),
    "schemas/steering.py:373-395": (
        "miworkbench",
        "backend/src/schemas/steering.py",
        "class StrengthSweepResponse(BaseModel):",
        None,
    ),
    "schemas/steering.py:628-677": (
        "miworkbench",
        "backend/src/schemas/steering.py",
        "class CombinedSteeringResponse(BaseModel):",
        None,
    ),
    "schemas/dataset.py:180-184": (
        "miworkbench",
        "backend/src/schemas/dataset.py",
        "data: list[DatasetResponse]",
        None,
    ),
    "schemas/model.py:157-161": (
        "miworkbench",
        "backend/src/schemas/model.py",
        "data: list[ModelResponse]",
        None,
    ),
    "schemas/probe_monitor.py:64": (
        "miworkbench",
        "backend/src/schemas/probe_monitor.py",
        "MAX_UNSAMPLED_EVAL_ROWS: int = 20000",
        None,
    ),
    "probe_monitors.py:387-402": (
        "miworkbench",
        "backend/src/api/v1/endpoints/probe_monitors.py",
        'rows: int = Field(2000, ge=100, le=50_000, description="Rows to generate")\n'
        "    seed: int = Field(0, ge=0, le=2**31 - 1,",
        None,
    ),
    "services/eval_sample_size.py:28-43": (
        "miworkbench",
        "backend/src/services/eval_sample_size.py",
        "def too_large_to_score_whole(",
        None,
    ),
    "version_finalize.py:672-705": (
        "midataworks",
        "backend/src/services/version_finalize.py",
        "transitive_sources(session, [*inputs, *ancestors])",
        None,
    ),
    "lineage_service.py:129-190": (
        "midataworks",
        "backend/src/services/lineage_service.py",
        '"rule_sources": [',
        None,
    ),
    "versions.py:90-95": (
        "midataworks",
        "backend/src/api/v1/endpoints/versions.py",
        "Writes nothing; never gated",
        None,
    ),
    "publishing.py:138": (
        "midataworks",
        "backend/src/api/v1/endpoints/publishing.py",
        "it re-runs them itself",
        None,
    ),
    "schemas/publishing.py:140-142": (
        "midataworks",
        "backend/src/schemas/publishing.py",
        'Annotated[str, code_set("src.services.approval_service.APPROVAL_ID_PATTERN")] | None',
        None,
    ),
    "schemas/publishing.py:19": (
        "midataworks",
        "backend/src/schemas/publishing.py",
        'REPO_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,95}/[A-Za-z0-9][A-Za-z0-9._-]{0,95}$"',
        None,
    ),
    "core/agent_origin.py:377-379": (
        "midataworks",
        "backend/src/core/agent_origin.py",
        "payload.update(await enrich(values, db))",
        None,
    ),
    "models/detector_send.py:36-44": (
        "midataworks",
        "backend/src/models/detector_send.py",
        '"cancelled",\n    "rejected",\n)',
        None,
    ),
    "models/dataset.py:18": (
        "midataworks",
        "backend/src/models/dataset.py",
        'DATASET_NAME_PATTERN = "^[a-z0-9][a-z0-9-]{0,99}$"',
        None,
    ),
    "services/build_plan_service.py:222-237": (
        "midataworks",
        "backend/src/services/build_plan_service.py",
        '"agent_needs_approval": bool(steps) and window + counted > threshold',
        None,
    ),
    "send_service.py:835-855": (
        "midataworks",
        "backend/src/services/detector_sets/send_service.py",
        '"calibration_dataset_id": ids("calibration_negatives")[0]',
        None,
    ),
    "miForge/backend/src/mcp_server/server.py:425-431": (
        "miforge",
        "backend/src/mcp_server/server.py",
        "DNS-rebinding protection with a loopback-only ``Host`` allow-list",
        None,
    ),
}

#: The snapshot commit each app's pin-relative citations (``MISERVER_LINES``, and ``SIBLING_LINES``
#: entries whose commit is ``None``) were last checked at by ``tests/cross_repo`` (2026-12-21).
#: ``tests/contract/test_source_citations.py`` (CI, no sibling checkout) fails when a re-vendor moves
#: a snapshot's ``commit`` without this moving with it: a moved pin silently re-targets every such
#: citation, and only the cross-repo run can say whether its lines still hold. To re-vendor: run
#: ``tests/cross_repo/test_*citations_live.py`` with the siblings present against the new pin,
#: re-pin every citation it fails (the source comment and its key here), then set the commit here.
CHECKED_AT: Final[dict[str, str]] = {
    "miserver": "6a467282",
    "midataworks": "6b9d7cf8",
    "miworkbench": "f7a6d771c",
    "miforge": "e734cbcc",
}
