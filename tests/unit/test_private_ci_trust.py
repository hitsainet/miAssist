"""The private gate's wiring, read from the parsed workflow YAML (Foundation task 3.4).

Shape adapted from miForge's ``backend/tests/unit/test_private_ci_trust.py`` (docs/REUSE.md):

1. ``sync-to-clean.yml``'s ``gate`` job runs ``.github/scripts/private_ci_gate.py`` before the
   ``sync`` job, which ``needs`` it and publishes exactly the commit the gate passed.
2. ``REQUIRED_WORKFLOWS`` names every CI workflow that runs on ``main`` here, except
   ``docs-check.yml`` (the named exemption).
3. A missing run is a REFUSAL, never a pass (the gate script, run with a fake API).
4. On the mirror, ``docker-images.yml``'s build needs the ``private-ci`` job requiring the trailers.
5. ``sync-main-to-gitops-pilot.yml`` (2026-11-28) waits for the same gate and merges exactly the
   commit it passed into gitops/pilot, the branch ArgoCD deploys from, never backwards (§5, which
   also runs the sync's steps against a local origin).
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = REPO_ROOT / ".github" / "workflows"
GATE_SCRIPT = REPO_ROOT / ".github" / "scripts" / "private_ci_gate.py"
EXEMPT = {
    "docs-tests.yml": (
        "runs only the tests that read the private 0xcc/ chain, which never ships; "
        "the full suites run them too"
    ),
    "docs-check.yml": "validates the private 0xcc/ chain; it gates no image",
    # 002 FTASKS 9.2, 9.2a: dispatch/schedule only; they test today's app servers or a release
    # candidate's reference age, not the pushed commit's code.
    "eval-baseline.yml": "weekly baseline of today's app MCP servers (002 TD-7); gates no image",
    "eval-prerelease.yml": "dispatch-only pre-release reference-age run (002 FR-002.12a, A31)",
}


def load(name: str) -> dict[str, Any]:
    doc: dict[str, Any] = yaml.safe_load((WORKFLOWS / name).read_text())
    doc["on"] = doc.pop(True, doc.get("on"))  # PyYAML reads the bare key `on` as True
    return doc


def _runs_here(job: dict[str, Any]) -> bool:
    cond = str(job.get("if", ""))
    return not (
        "github.repository" in cond and "hitsainet/" in cond and "Onegaishimas/" not in cond
    )


def private_ci_workflows() -> set[str]:
    out = set()
    for path in sorted(WORKFLOWS.glob("*.yml")):
        doc = load(path.name)
        on = doc["on"] if isinstance(doc["on"], dict) else dict.fromkeys(doc["on"])
        if "pull_request" not in on or "push" not in on:
            continue
        branches = (on["push"] or {}).get("branches")
        if branches is not None and "main" not in branches:
            continue
        if any(_runs_here(job) for job in doc["jobs"].values()):
            out.add(path.name)
    return out - set(EXEMPT)


def test_required_workflows_name_every_ci_workflow() -> None:
    gate = load("sync-to-clean.yml")["jobs"]["gate"]
    required = {w.strip() for w in gate["env"]["REQUIRED_WORKFLOWS"].split() if w.strip()}
    assert required == private_ci_workflows()
    assert required == {"backend-tests.yml", "manual-ci.yml", "eval-tier1a.yml"}
    assert set(EXEMPT) <= {p.name for p in WORKFLOWS.glob("*.yml")}


def test_gate_runs_before_the_sync() -> None:
    jobs = load("sync-to-clean.yml")["jobs"]
    gate = jobs["gate"]
    run = next(s for s in gate["steps"] if s.get("id") == "gate")
    assert run["run"].strip() == "python .github/scripts/private_ci_gate.py"
    # Exact, not "contains": with no workflow `permissions:` the token gets the repository's
    # default, which may be write (train ma-gate review 2026-11-28, mutation P1 survived).
    assert load("sync-to-clean.yml")["permissions"] == {"contents": "read"}
    assert gate["permissions"] == {"actions": "read", "contents": "read"}
    sync = jobs["sync"]
    assert "permissions" not in sync, "the mirror push uses HITSAINET_SYNC, not this token"
    assert sync["needs"] == "gate" or "gate" in sync["needs"]
    assert "always()" not in str(sync.get("if", ""))
    pushers = {name for name, job in jobs.items() if "HITSAINET_SYNC" in json.dumps(job)}
    assert pushers == {"sync"}
    checkout = next(
        s for s in sync["steps"] if str(s.get("uses", "")).startswith("actions/checkout")
    )
    assert checkout["with"]["ref"] == "${{ needs.gate.outputs.sha }}"


def test_repository_guards_name_miassist() -> None:
    jobs = load("sync-to-clean.yml")["jobs"]
    for job in jobs.values():
        assert "Onegaishimas/miAssist" in job["if"] and "Onegaishimas/miassist" in job["if"]
    assert jobs["sync"]["env"]["MIRROR"] == "hitsainet/miAssist"


def _gate_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("private_ci_gate", GATE_SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _gate(runs: list[dict[str, Any]]) -> Any:
    module = _gate_module()

    def fake_get(path: str) -> dict[str, Any]:
        if "/jobs" in path:
            return {"jobs": []}
        return {"workflow_runs": runs}

    clock = iter(range(0, 10_000, 100))
    return module.Gate(
        "Onegaishimas/miAssist",
        "a" * 40,
        REPO_ROOT,
        get=fake_get,
        sleep=lambda _s: None,
        clock=lambda: float(next(clock)),
        timeout=1000,
        grace=200,
        interval=1,
    )


def test_missing_run_is_a_refusal() -> None:
    ok, message = _gate([]).check("backend-tests.yml")
    assert ok is False
    assert "no run" in message


def test_failed_run_refuses_and_passed_run_passes() -> None:
    base = {"event": "push", "status": "completed", "id": 1, "created_at": "x", "run_attempt": 1}
    assert _gate([{**base, "conclusion": "failure"}]).check("backend-tests.yml")[0] is False
    assert _gate([{**base, "conclusion": "success"}]).check("backend-tests.yml")[0] is True


def test_empty_required_list_refuses(monkeypatch: Any) -> None:
    module = _gate_module()
    monkeypatch.setenv("GITHUB_REPOSITORY", "Onegaishimas/miAssist")
    monkeypatch.setenv("SHA", "a" * 40)
    monkeypatch.setenv("REQUIRED_WORKFLOWS", "")
    assert module.main() == 1


def test_mirror_build_requires_the_trailers() -> None:
    doc = load("docker-images.yml")
    jobs = doc["jobs"]
    assert "private-ci" in jobs["build"]["needs"]
    script = "\n".join(s.get("run", "") for s in jobs["private-ci"]["steps"])
    assert "Private-CI: " in script and "Source-Commit: " in script and "exit 1" in script
    for job in jobs.values():
        assert "hitsainet/miAssist" in job["if"] and "Onegaishimas" not in job["if"]


# ── helpers for §5 (the names the shared §5 text uses) ───────────────────────────────

PRIVATE = "Onegaishimas/miAssist"
_load = load
_private_ci_workflows = private_ci_workflows


def _step(job: dict, name: str) -> dict:
    return next(s for s in job["steps"] if s.get("name") == name)


def _bash(script: str, cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess:
    full = {**os.environ, **env}
    return subprocess.run(
        ["bash", "-e", "-c", script], cwd=cwd, env=full, capture_output=True, text=True, check=False
    )


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def _run(i, sha, status="completed", conclusion="success", event="push"):
    return {
        "id": i,
        "head_sha": sha,
        "status": status,
        "conclusion": conclusion,
        "event": event,
        "created_at": f"2026-10-20T00:00:{i:02d}Z",
        "run_attempt": 1,
    }


# ── 5. the gitops sync is gated too (2026-11-28; miServer ENH-011 SV-1) ──────────────
#
# `sync-main-to-gitops-pilot.yml` merges main into the branch ArgoCD deploys from. Until
# 2026-11-28 it ran on every push with no `needs:` and merged whatever `origin/main` was, so a
# manifest change reached the cluster while its CI was red (it happened in miForge that day).
# It now waits for the same gate as the mirror and merges exactly the commit the gate passed.
# Every assertion reads the parsed workflow or RUNS its steps.

GITOPS = "sync-main-to-gitops-pilot.yml"
GATE_RUN = "python .github/scripts/private_ci_gate.py"
GITOPS_PIN = "gitops/pilot/.argocd-source-miassist.yaml"
GITOPS_APP = "gitops/pilot/app.yaml"
# Whether the converge also deletes tracked files the gated commit lacks (gitops/pilot-only drift).
GITOPS_DROPS_DRIFT = False


def _gate_job_names(jobs: dict) -> set[str]:
    """Jobs that run the private CI gate script."""
    return {
        k
        for k, j in jobs.items()
        if any((s.get("run") or "").strip() == GATE_RUN for s in j.get("steps", []))
    }


def _needs(job: dict) -> list[str]:
    needs = job.get("needs") or []
    return [needs] if isinstance(needs, str) else list(needs)


def _gitops_gate_name() -> str:
    jobs = _load(GITOPS)["jobs"]
    gates = _gate_job_names(jobs)
    assert len(gates) == 1, f"the gitops sync must have exactly one private-CI gate job: {gates}"
    return next(iter(gates))


def _required(job: dict) -> set[str]:
    return {w.strip() for w in job["env"]["REQUIRED_WORKFLOWS"].split() if w.strip()}


def test_the_gitops_sync_needs_a_gate_that_requires_private_ci():
    doc = _load(GITOPS)
    jobs = doc["jobs"]
    name = _gitops_gate_name()
    gate = jobs[name]
    assert "backend-tests.yml" in _required(gate)
    mirror = _load("sync-to-clean.yml")["jobs"]["gate"]
    assert _required(gate) == _required(mirror) == _private_ci_workflows(), (
        "the gitops gate requires the same CI as the mirror's gate: what may not reach the "
        "mirror may not reach the cluster either"
    )
    assert gate["permissions"].get("actions") == "read", "the gate lists runs and jobs"
    assert gate["permissions"].get("contents") != "write", "the gate only reads"
    # Exact sets (train ma-gate review 2026-11-28: dropping the workflow's `permissions:` block,
    # which hands every job the repository's default token, survived the "!= write" check).
    assert doc.get("permissions") == {"contents": "read"}, "workflow default: read only"
    assert gate["permissions"] == {"actions": "read", "contents": "read"}, gate["permissions"]
    assert jobs["sync"].get("permissions") == {"contents": "write"}, jobs["sync"].get("permissions")
    run = _step(gate, "Require private CI to have passed for this commit")
    assert run["run"].strip() == GATE_RUN and run["id"] == "gate"
    assert gate["outputs"]["sha"] == "${{ steps.gate.outputs.sha }}"
    assert str(gate.get("if", "")) == str(
        jobs["sync"].get("if", "")
    ), "the gate and the sync run in the same (private) repository"
    # The only job that can write is `sync`, and it cannot start without the gate.
    assert (doc.get("permissions") or {}).get("contents") != "write", "workflow default writes"
    writers = {
        k for k, j in jobs.items() if (j.get("permissions") or {}).get("contents") == "write"
    }
    assert writers == {"sync"}, writers
    assert name in _needs(jobs["sync"]), "sync must `needs:` the gate"
    # The sync works on the branch ArgoCD reads, with the full history the two "never backwards"
    # checks and the ancestry skip read (a shallow clone cannot see what gitops/pilot holds).
    checkout = next(
        s for s in jobs["sync"]["steps"] if str(s.get("uses", "")).startswith("actions/checkout")
    )
    assert checkout["with"]["ref"] == "gitops/pilot", checkout
    assert checkout["with"]["fetch-depth"] == 0, checkout
    cond = str(jobs["sync"].get("if", ""))
    assert not any(
        f in cond for f in ("always()", "failure()", "cancelled()")
    ), f"sync would run over a failed gate: {cond}"
    on = doc["on"]
    assert set(on) == {"push", "workflow_dispatch"} and on["push"]["branches"] == ["main"], on
    assert doc["concurrency"]["cancel-in-progress"] is False, "syncs run one at a time, in order"


_EXPR = re.compile(
    r"\$\{\{\s*(?P<ctx>[\w.]+)\s*==\s*'(?P<lit>[^']*)'\s*&&\s*(?P<then>[\w.]+)\s*\|\|\s*"
    r"'(?P<else>[^']*)'\s*\}\}"
)


def _eval_ref(expr: str, ctx: dict[str, str]) -> str:
    """Evaluate the one expression shape the gate's checkout ref may use (`a == 'x' && b || 'y'`),
    or return a plain ref unchanged; anything else fails the test, so a new shape is looked at."""
    if "${{" not in expr:
        return expr
    m = _EXPR.fullmatch(expr.strip())
    assert m, f"unsupported checkout ref expression: {expr!r}"
    if ctx[m["ctx"]] == m["lit"] and ctx[m["then"]]:
        return ctx[m["then"]]
    return m["else"]


@pytest.mark.parametrize("event", ["push", "workflow_dispatch"])
def test_the_gitops_gate_gates_the_pushed_commit_or_mains_head_on_a_dispatch(tmp_path, event):
    gate = _load(GITOPS)["jobs"][_gitops_gate_name()]
    checkout = next(
        s for s in gate["steps"] if str(s.get("uses", "")).startswith("actions/checkout")
    )
    assert checkout["with"]["fetch-depth"] == 0, "the path-filter fallback reads ancestry"
    run = _step(gate, "Require private CI to have passed for this commit")
    assert run["env"]["SHA"] == "${{ steps.target.outputs.sha }}", run["env"]["SHA"]
    target = next(s for s in gate["steps"] if s.get("id") == "target")
    names = [s.get("name") for s in gate["steps"]]
    assert names.index(target["name"]) < names.index(run["name"])
    # A repository whose main has moved on past the pushed commit, with a side branch that a
    # dispatch could be started from.
    repo = tmp_path / "r"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    commit = ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m")
    _git(repo, *commit, "pushed")
    pushed = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", "-q", "-b", "side")
    _git(repo, *commit, "side")
    side = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", "-q", "main")
    _git(repo, *commit, "main head")
    head = _git(repo, "rev-parse", "HEAD")
    # On a push github.sha is the pushed commit; on a dispatch it is the dispatching ref's head.
    ctx = {"github.event_name": event, "github.sha": pushed if event == "push" else side}
    ref = _eval_ref(str(checkout["with"]["ref"]), ctx)
    _git(repo, "checkout", "-q", ref)
    out = tmp_path / "out"
    out.write_text("")
    res = _bash(target["run"], repo, {"GITHUB_OUTPUT": str(out)})
    assert res.returncode == 0, res.stdout + res.stderr
    want = pushed if event == "push" else head
    assert out.read_text().strip() == f"sha={want}", (event, ref)


def _gated_ref_forms(step: dict, gate: str) -> set[str]:
    """The spellings by which a step's script can name the gated commit."""
    expr = f"${{{{ needs.{gate}.outputs.sha }}}}"
    forms = {expr}
    for var, value in (step.get("env") or {}).items():
        if value == expr:
            forms |= {f'"${var}"', f'"${{{var}}}"', f'"${var}:', f'"${{{var}}}:'}
    return forms


def _commands(script: str) -> list[str]:
    """The script's commands, with backslash continuations joined."""
    return [c.strip() for c in script.replace("\\\n", " ").splitlines() if c.strip()]


def test_every_merge_and_converge_in_the_gitops_sync_reads_the_gated_sha():
    jobs = _load(GITOPS)["jobs"]
    gate = _gitops_gate_name()
    sync = jobs["sync"]
    seen = {"merge": 0, "converge": 0, "merge-base": 0, "drop": 0}
    for step in sync["steps"]:
        forms = _gated_ref_forms(step, gate)
        for cmd in _commands(step.get("run") or ""):
            if cmd.startswith("#"):
                continue
            kind = None
            if "git merge-base" in cmd:
                kind = "merge-base"
            elif "git merge " in cmd:
                kind = "merge"
            elif "git checkout " in cmd and " -- ." in cmd:
                kind = "converge"
            elif "git cat-file -e" in cmd:
                kind = "drop"
            if kind is None:
                continue
            seen[kind] += 1
            assert "origin/main" not in cmd, f"{step.get('name')}: reads origin/main: {cmd}"
            assert any(
                f in cmd for f in forms
            ), f"{step.get('name')}: {kind} does not read needs.{gate}.outputs.sha: {cmd}"
        assert "GITHUB_SHA" not in (step.get("run") or "") and "github.sha" not in json.dumps(
            step
        ), f"{step.get('name')}: the triggering commit is not necessarily the gated one"
    if not GITOPS_DROPS_DRIFT:
        assert seen.pop("drop") == 0, "a drift drop exists: set GITOPS_DROPS_DRIFT"
    assert all(seen.values()), seen


# ── the gitops sync, run end to end against a local origin ───────────────────────────


def _commit(repo: Path, msg: str, files: dict[str, str]) -> str:
    for rel, text in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", msg)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def gitops_origin(tmp_path):
    """origin: main A -> B -> C (C deletes a file); gitops/pilot = A + an image pin + drift."""
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    dev = tmp_path / "dev"
    _git(tmp_path, "clone", "-q", str(origin), str(dev))
    _git(dev, "checkout", "-q", "-b", "main")
    a = _commit(dev, "A", {GITOPS_APP: "image: v1\n", "old.txt": "x\n"})
    _git(dev, "switch", "-q", "-c", "gitops/pilot")
    _commit(dev, "pin", {GITOPS_PIN: "pinned: digest-1\n", "pilot-only.txt": "drift\n"})
    _git(dev, "switch", "-q", "main")
    b = _commit(dev, "B", {GITOPS_APP: "image: v2\n"})
    (dev / "old.txt").unlink()
    c = _commit(dev, "C", {GITOPS_APP: "image: v3\n"})
    _git(dev, "push", "-q", "origin", "main", "gitops/pilot")
    return SimpleNamespace(origin=origin, tmp=tmp_path, a=a, b=b, c=c)


def _eval_if(cond: str, outputs: dict[str, dict[str, str]]) -> bool:
    """The few step conditions the gitops sync may use: `steps.X.outputs.Y != 'Z'` joined by &&."""
    if not cond:
        return True
    ok = True
    for part in str(cond).replace("${{", "").replace("}}", "").split("&&"):
        m = re.fullmatch(r"\s*steps\.(\w+)\.outputs\.(\w+)\s*(!=|==)\s*'([^']*)'\s*", part)
        assert m, f"unsupported step condition in the gitops sync: {cond!r}"
        sid, key, op, val = m.groups()
        got = outputs.get(sid, {}).get(key, "")
        ok &= (got != val) if op == "!=" else (got == val)
    return ok


def _run_gitops_sync(env, sha: str, label: str, before_push=None):
    """Run every `run:` step of the sync job, in order, the way Actions would. `before_push`
    runs just before the push step (to make Image Updater win the race)."""
    jobs = _load(GITOPS)["jobs"]
    gate = _gitops_gate_name()
    sync = jobs["sync"]
    work = env.tmp / f"run-{label}"
    # Clone the way the job's own checkout step says (train ma-gate review 2026-11-28: a hard-coded
    # `gitops/pilot` here let `ref: main` survive, a sync that skips every merge and stays green).
    # actions/checkout: fetch-depth 0 fetches every branch; N > 0 fetches N commits of the ref only.
    checkout = next(
        s for s in sync["steps"] if str(s.get("uses", "")).startswith("actions/checkout")
    )
    ref = str(checkout["with"]["ref"])
    depth = int(checkout["with"].get("fetch-depth", 1))
    if depth == 0:
        _git(env.tmp, "clone", "-q", str(env.origin), str(work))
        _git(work, "switch", "-q", ref)  # not checkout: may be a path too
    else:
        _git(
            env.tmp, "clone", "-q", f"--depth={depth}", "-b", ref, f"file://{env.origin}", str(work)
        )
    expr = f"${{{{ needs.{gate}.outputs.sha }}}}"
    outputs: dict[str, dict[str, str]] = {}
    log = []
    job_env = {k: str(v) for k, v in (sync.get("env") or {}).items()}
    for step in sync["steps"]:
        if "run" not in step:
            continue
        cond = str(step.get("if", ""))
        assert not any(
            f in cond for f in ("always()", "failure()", "cancelled()")
        ), f"{step.get('name')} would run after a failed step"
        if not _eval_if(cond, outputs):
            log.append((step.get("name"), "skipped", ""))
            continue
        if before_push and str(step.get("name", "")).startswith("Push"):
            before_push()
        out = env.tmp / f"out-{label}-{len(log)}"
        out.write_text("")
        step_env = dict(job_env)
        step_env |= {k: (sha if v == expr else str(v)) for k, v in (step.get("env") or {}).items()}
        step_env["GITHUB_OUTPUT"] = str(out)
        res = _bash(step["run"].replace(expr, sha), work, step_env)
        if step.get("id"):
            outputs[step["id"]] = dict(
                line.split("=", 1) for line in out.read_text().splitlines() if "=" in line
            )
        log.append((step.get("name"), res.returncode, res.stdout + res.stderr))
        if res.returncode != 0:
            return SimpleNamespace(ok=False, log=log, work=work)
    return SimpleNamespace(ok=True, log=log, work=work)


def _pilot_tree(env) -> dict[str, str]:
    check = env.tmp / f"check-{len(list(env.tmp.iterdir()))}"
    _git(env.tmp, "clone", "-q", "-b", "gitops/pilot", str(env.origin), str(check))
    return {
        str(p.relative_to(check)): p.read_text()
        for p in check.rglob("*")
        if p.is_file() and ".git" not in p.relative_to(check).parts
    }


def _pilot_head(env) -> str:
    return _git(env.tmp, "--git-dir", str(env.origin), "rev-parse", "gitops/pilot")


def _held(env, sha: str) -> bool:
    """True when `sha` (by hash) is an ancestor of origin's gitops/pilot."""
    cmd = ["git", "--git-dir", str(env.origin), "merge-base", "--is-ancestor", sha, "gitops/pilot"]
    return subprocess.run(cmd, capture_output=True, check=False).returncode == 0


def _step_names() -> list[str]:
    return [s.get("name") for s in _load(GITOPS)["jobs"]["sync"]["steps"]]


def _image_updater_wins(env, digest: str):
    """A callable that pushes an Image Updater pin commit to origin's gitops/pilot."""
    updater = env.tmp / f"image-updater-{digest}"

    def push():
        _git(env.tmp, "clone", "-q", "-b", "gitops/pilot", str(env.origin), str(updater))
        _commit(updater, "build: automatic update", {GITOPS_PIN: f"pinned: {digest}\n"})
        _git(updater, "push", "-q", "origin", "gitops/pilot")

    push.repo = updater
    return push


def test_the_gitops_sync_merges_the_gated_commit_not_mains_head(gitops_origin):
    env = gitops_origin
    # main's head is C, but the gate passed B: gitops/pilot must hold B's manifests, not C's.
    res = _run_gitops_sync(env, env.b, "b")
    assert res.ok, res.log
    tree = _pilot_tree(env)
    assert tree[GITOPS_APP] == "image: v2\n", "merged something other than the gated B"
    assert tree["old.txt"] == "x\n", "C's deletion arrived although only B was gated"
    assert (
        tree[GITOPS_PIN] == "pinned: digest-1\n"
    ), "the image pin file is the pinner's, not main's"
    assert ("pilot-only.txt" not in tree) is GITOPS_DROPS_DRIFT, "the drift drop changed"
    assert _held(env, env.b)
    # Then C is gated: forward moves work, and converge drops what C deleted.
    res = _run_gitops_sync(env, env.c, "c")
    assert res.ok, res.log
    tree = _pilot_tree(env)
    assert tree[GITOPS_APP] == "image: v3\n" and "old.txt" not in tree
    assert tree[GITOPS_PIN] == "pinned: digest-1\n"


def test_the_gitops_sync_never_moves_gitops_pilot_backwards(gitops_origin):
    env = gitops_origin
    assert _run_gitops_sync(env, env.c, "c").ok
    before = _pilot_head(env)
    # A gate for the older A finishes after C was merged (out of order): refuse, loudly.
    res = _run_gitops_sync(env, env.a, "a")
    assert not res.ok, f"the sync accepted an older commit than one it already merged: {res.log}"
    failed = res.log[-1]
    assert "backwards" in failed[2], failed
    names = _step_names()
    assert names.index(failed[0]) < names.index(
        next(n for n in names if n and n.startswith("Merge"))
    ), "the ordering check must run before the merge"
    assert _pilot_head(env) == before, "gitops/pilot moved"
    tree = _pilot_tree(env)
    assert tree[GITOPS_APP] == "image: v3\n" and "old.txt" not in tree
    # Re-running the commit already merged is a no-op, not a failure.
    res = _run_gitops_sync(env, env.c, "c-again")
    assert res.ok, res.log
    ran = [str(n) for n, rc, _ in res.log if rc != "skipped"]
    assert not any(n.startswith(("Merge", "Converge", "Push")) for n in ran), ran
    assert _pilot_head(env) == before


def test_the_gitops_sync_refuses_when_the_gate_named_no_commit(gitops_origin):
    env = gitops_origin
    before = _pilot_head(env)
    res = _run_gitops_sync(env, "", "empty")
    assert not res.ok, res.log
    names = _step_names()
    merge = next(n for n in names if n and n.startswith("Merge"))
    assert names.index(res.log[-1][0]) < names.index(merge), res.log
    assert "named no commit" in res.log[-1][2], res.log[-1]
    assert _pilot_head(env) == before


def test_the_gitops_sync_survives_a_race_with_image_updater(gitops_origin):
    """Image Updater pushes a new pin between the sync's merge and its push: the push is
    refused, the retry rebases onto the pin commit and pushes, and both writes survive."""
    env = gitops_origin
    wins = _image_updater_wins(env, "digest-2")
    res = _run_gitops_sync(env, env.b, "race", before_push=wins)
    assert res.ok, res.log
    push = res.log[-1]
    assert push[0].startswith("Push") and "attempt 1 failed" in push[2], push
    tree = _pilot_tree(env)
    assert tree[GITOPS_PIN] == "pinned: digest-2\n", "the sync overwrote Image Updater's new pin"
    assert tree[GITOPS_APP] == "image: v2\n", "the gated B did not land"
    assert ("pilot-only.txt" not in tree) is GITOPS_DROPS_DRIFT
    assert _held(env, _git(wins.repo, "rev-parse", "HEAD")), "Image Updater's commit was dropped"


def test_the_gitops_sync_never_moves_backwards_after_a_race_flattened_its_merge(gitops_origin):
    """The push retry's rebase re-creates C under a new hash. A later re-run of B's older run
    (say, after a flaky gate) must still be refused: a hash-only check let it through, and the
    converge put B's manifests back over C's (miForge e6af8991 reproduced it, 2026-11-28)."""
    env = gitops_origin
    assert _run_gitops_sync(env, env.c, "c", before_push=_image_updater_wins(env, "digest-2")).ok
    assert not _held(
        env, env.c
    ), "precondition: the race no longer flattens the merge - revisit this test"
    before = _pilot_head(env)
    res = _run_gitops_sync(env, env.b, "b-rerun")
    assert not res.ok, f"an older gated commit converged after a race: {res.log}"
    assert res.log[-1][0] == "Never move gitops/pilot backwards", res.log[-1]
    assert "backwards" in res.log[-1][2] and env.c in res.log[-1][2], res.log[-1]
    assert _pilot_head(env) == before, "gitops/pilot moved"
    tree = _pilot_tree(env)
    assert tree[GITOPS_APP] == "image: v3\n" and "old.txt" not in tree
    assert tree[GITOPS_PIN] == "pinned: digest-2\n"
    # The newest commit is still accepted after the race (no spurious refusal).
    assert _run_gitops_sync(env, env.c, "c-again").ok
    assert _pilot_tree(env)[GITOPS_APP] == "image: v3\n"


# ── the gate script, run with the gitops gate's own environment ─────────────────────


class _Verdicts:
    """A fake GitHub API answering one completed push run per workflow, by conclusion."""

    def __init__(self, sha: str, conclusions: dict[str, str]):
        self.sha, self.conclusions = sha, conclusions

    def __call__(self, path: str):
        if "/jobs?" in path:
            run_id = int(path.split("/runs/")[1].split("/")[0])
            wf = sorted(self.conclusions)[run_id]
            return {"jobs": [{"name": "all shards", "conclusion": self.conclusions[wf]}]}
        wf = path.split("/workflows/")[1].split("/")[0]
        if "head_sha=" not in path or wf not in self.conclusions:
            return {"workflow_runs": []}
        i = sorted(self.conclusions).index(wf)
        return {"workflow_runs": [_run(i, self.sha, conclusion=self.conclusions[wf])]}


def _gitops_gate_main(monkeypatch, tmp_path, conclusions: dict[str, str]):
    """Run the gate script's main() with the gitops gate job's REAL env, against the real
    workflow files, answering each required workflow's run with the given conclusion."""
    mod = _gate_module()
    gate = _load(GITOPS)["jobs"][_gitops_gate_name()]
    sha = "f" * 40
    real = mod.Gate
    api = _Verdicts(sha, conclusions)
    monkeypatch.setattr(
        mod,
        "Gate",
        lambda repo, s, root: real(
            repo, s, root, get=api, sleep=lambda _: None, clock=iter(range(0, 10**6, 60)).__next__
        ),
    )
    out = tmp_path / "gate-out"
    out.write_text("")
    monkeypatch.chdir(REPO_ROOT)
    monkeypatch.setenv("GITHUB_REPOSITORY", PRIVATE)
    monkeypatch.setenv("SHA", sha)
    monkeypatch.setenv("REQUIRED_WORKFLOWS", gate["env"]["REQUIRED_WORKFLOWS"])
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    return mod.main(), out.read_text(), sha


def test_the_gitops_gate_passes_the_commit_when_every_required_workflow_passed(
    monkeypatch, tmp_path
):
    required = _required(_load(GITOPS)["jobs"][_gitops_gate_name()])
    code, output, sha = _gitops_gate_main(monkeypatch, tmp_path, dict.fromkeys(required, "success"))
    assert code == 0 and output == f"sha={sha}\n", output


@pytest.mark.parametrize("red", ["backend-tests.yml", "manual-ci.yml", "eval-tier1a.yml"])
def test_a_red_required_check_gives_the_gitops_sync_no_commit(monkeypatch, tmp_path, red):
    """One required workflow red for the pushed commit: the gate exits 1 and names no commit,
    and `sync` (which needs the gate) never starts. The list comes from the gate's own env."""
    required = _required(_load(GITOPS)["jobs"][_gitops_gate_name()])
    assert red in required, f"{red} is CI on main here, so the gitops gate must require it"
    conclusions = dict.fromkeys(required, "success")
    conclusions[red] = "failure"
    code, output, _ = _gitops_gate_main(monkeypatch, tmp_path, conclusions)
    assert code == 1 and "sha=" not in output, output


def test_the_converge_leaves_the_pin_to_the_pinner_even_if_main_carries_a_copy(tmp_path):
    """main must never track the pin file, but if a commit ever does, the converge must still not
    overwrite Image Updater's newer pin with main's stale one (the `:(exclude)` pathspec)."""
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    dev = tmp_path / "dev"
    _git(tmp_path, "clone", "-q", str(origin), str(dev))
    _git(dev, "checkout", "-q", "-b", "main")
    a = _commit(dev, "A", {GITOPS_APP: "image: v1\n", GITOPS_PIN: "pinned: stale\n"})
    _git(dev, "switch", "-q", "-c", "gitops/pilot")
    _commit(dev, "pin", {GITOPS_PIN: "pinned: digest-1\n"})
    _git(dev, "switch", "-q", "main")
    b = _commit(dev, "B", {GITOPS_APP: "image: v2\n"})
    _git(dev, "push", "-q", "origin", "main", "gitops/pilot")
    env = SimpleNamespace(origin=origin, tmp=tmp_path, a=a, b=b)
    res = _run_gitops_sync(env, b, "b")
    assert res.ok, res.log
    tree = _pilot_tree(env)
    assert tree[GITOPS_APP] == "image: v2\n"
    assert tree[GITOPS_PIN] == "pinned: digest-1\n", "main's stale pin overwrote Image Updater's"
