"""Cells, verdicts, comparability, the bar, the baseline's coverage and live row, tier agreement and
the release verdict (FR-002.30-FR-002.34, FR-002.37, FR-002.37a, FR-002.39, FR-002.44-FR-002.46;
FTID §3.8, §7.2; TD-8, TD-9). ``summary.json`` first; ``REPORT.md`` is rendered from it only."""

from __future__ import annotations

import json
import math
import statistics
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from miassist_eval import bar as barmod
from miassist_eval import classes, schemas
from miassist_eval import thresholds as register
from miassist_eval.clock import to_et

PASS, FAIL, NOT_MEASURED, NOT_RUN = "PASS", "FAIL", "NOT MEASURED", "NOT RUN"
BAR_MET, BAR_NOT_MET, NO_VERDICT = "BAR MET", "BAR NOT MET", "NO VERDICT"
PROVISIONAL = "PROVISIONAL BAR"
LOW_COVERAGE = "LOW COVERAGE"
FEW_BASELINE_SURVIVORS = "few_baseline_survivors"
#: Under this many successful baseline runs the baseline median is flagged (FR-008.16; register:
#: ``to_be_measured``, F11 sensitivity on baseline data).
FEW_SURVIVORS_UNDER = 5
#: Each constant below is registered with its source in ``thresholds.py`` (008 FR-008.21).
BASELINE_MIN_SURVIVORS = 3
COVERAGE_LOW_UNDER = 0.70
LIVE_DISAGREE_ABOVE = 0.25
TIER_SUCCESS_UNDER = 0.5
TIER_FAILURE_AT = 0.9
DISPLAY_Z = 1.96
CellKey = tuple[str, str, str, str]  # playbook, client, surface, tier


def cell_key(r: Mapping[str, Any], playbook_of: Mapping[str, str]) -> CellKey:
    return (
        playbook_of.get(r["goal"]["id"], r["goal"]["id"]),
        r["client"]["name"],
        r["surface"],
        r["tier"],
    )


def first_n(records: Sequence[Mapping[str, Any]], n: int) -> list[Mapping[str, Any]]:
    """The first ``n`` valid runs in attempt order, ``n`` from the bar (FR-002.32, FR-008.15)."""
    ordered = sorted(records, key=lambda r: (r.get("attempt_order", 0), r["run_id"]))
    return [r for r in ordered if r["outcome"] != classes.INVALID][:n]


def _wilson_parts(k: int, n: int, z: float) -> tuple[float, float]:
    """Brown, Cai and DasGupta (2001), Eq. 4: the interval's centre and half-width."""
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return centre, half


def wilson_lower(k: int, n: int, z: float) -> float:
    """The UNROUNDED Wilson lower bound the verdict is decided on (FR-008.13, T1)."""
    centre, half = _wilson_parts(k, n, z)
    return centre - half


def wilson(k: int, n: int, z: float = DISPLAY_Z) -> tuple[float, float] | None:
    """The interval rounded to four places, for display only (T1)."""
    if n == 0:
        return None
    centre, half = _wilson_parts(k, n, z)
    # The lower end is floored (review of 008), so a displayed bound never reaches a bar the
    # exact value fails; it is clamped at 0, where float error can leave it a hair below.
    return (max(0.0, math.floor((centre - half) * 1e4) / 1e4), round(centre + half, 4))


def _meets(count: int, criterion: Mapping[str, Any]) -> bool:
    return wilson_lower(count, criterion["n"], criterion["z"]) >= float(criterion["lower_bound"])


def median(values: Sequence[float]) -> float | None:
    return statistics.median(values) if values else None


def verdicts(
    records: Sequence[Mapping[str, Any]], bar: Mapping[str, Any], baseline_median: float | None
) -> dict[str, str]:
    """PASS, FAIL, NOT MEASURED or NOT RUN per criterion (FTID §7.2)."""
    if bar.get("schema") != barmod.V2:
        raise classes.Refusal(classes.BAR_V1_NOT_JUDGED, str(bar.get("schema")))
    if not records:
        return {"success": NOT_RUN, "calls": NOT_RUN, "time": NOT_RUN}
    crit = bar["criteria"]
    succ, timed = crit["success"], crit["first_useful_active"]
    runs = first_n(records, succ["n"])
    if len(runs) < succ["n"]:
        return {"success": NOT_MEASURED, "calls": NOT_MEASURED, "time": NOT_MEASURED}
    ok = sum(r["outcome"] == classes.SUCCESS for r in runs)
    time_runs = first_n(records, timed["n"])
    fast = sum(
        r["time"].get("first_useful_active_s") is not None
        and r["time"]["first_useful_active_s"] < timed["seconds"]
        for r in time_runs
    )
    # Calls to success (PE-13): the median over SUCCESSFUL runs only; the all-run median is shown.
    succeeded = [r["calls"]["bar_calls"] for r in runs if r["outcome"] == classes.SUCCESS]
    mine = median(succeeded)
    if baseline_median is None or mine is None:
        calls = NOT_MEASURED
    else:
        calls = PASS if mine <= (1 - crit["calls_reduction"]["min"]) * baseline_median else FAIL
    if len(time_runs) < timed["n"]:
        time = NOT_MEASURED
    else:
        time = PASS if _meets(fast, timed) else FAIL
    return {
        "success": PASS if _meets(ok, succ) else FAIL,
        "calls": calls,
        "time": time,
    }


def baseline_median(
    records: Sequence[Mapping[str, Any]], reference_calls: int | None, n: int
) -> tuple[float | None, str, int]:
    """The baseline's median calls to success over its first ``n`` runs, with the basis and the
    number of successful runs it rests on (F11). Under 3 survivors the reference path is used."""
    succeeded = [
        r["calls"]["bar_calls"] for r in first_n(records, n) if r["outcome"] == classes.SUCCESS
    ]
    if len(succeeded) >= BASELINE_MIN_SURVIVORS:
        return median(succeeded), "baseline_runs", len(succeeded)
    ref = float(reference_calls) if reference_calls is not None else None
    return ref, "reference_path", len(succeeded)


def comparable(a: Mapping[str, Any], b: Mapping[str, Any]) -> str | None:
    """FR-002.31: one tier, one client, one model id served, one goal-set hash."""
    fields: tuple[tuple[str, tuple[str, ...]], ...] = (
        ("tier", ("tier",)),
        ("client", ("client", "name")),
        ("model id", ("model", "served")),
        ("goal set", ("goal", "goal_set_sha256")),
    )
    for name, path in fields:
        if _dig(a, path) != _dig(b, path):
            return f"{classes.NOT_COMPARABLE}: {name}"
    return None


def _dig(record: Mapping[str, Any], path: tuple[str, ...]) -> Any:
    node: Any = record
    for part in path:
        node = node[part]
    return node


def coverage(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """FR-002.37a: the baseline cell's coverage and its two success figures."""
    valid = [r for r in records if r["outcome"] != classes.INVALID]
    off = [r for r in valid if r.get("cls") == classes.OFF_RECORDING]
    on = [r for r in valid if r.get("cls") != classes.OFF_RECORDING]
    ok = sum(r["outcome"] == classes.SUCCESS for r in valid)
    share = (len(on) / len(valid)) if valid else None
    return {
        "coverage": share,
        "success_off_recording_as_failure": f"{ok}/{len(valid)}",
        "success_on_recording_only": f"{sum(r['outcome'] == classes.SUCCESS for r in on)}/{len(on)}",
        "off_recording": len(off),
        "flag": LOW_COVERAGE if share is not None and share < COVERAGE_LOW_UNDER else None,
    }


def live_row(live: Sequence[Mapping[str, Any]], replay_median: float | None) -> dict[str, Any]:
    calls = [r["calls"]["bar_calls"] for r in live]
    med = median(calls)
    flag = None
    if med is not None and replay_median:
        if abs(med - replay_median) / replay_median > LIVE_DISAGREE_ABOVE:
            flag = "live bar-calls differ from the replays by more than 25%"
    return {
        "runs": [
            {
                "run_id": r["run_id"],
                "outcome": r["outcome"],
                "bar_calls": r["calls"]["bar_calls"],
                "active_s": r["time"].get("active_s"),
            }
            for r in live
        ],
        "median_bar_calls": med,
        "flag": flag,
    }


def tier_agreement(
    live: Mapping[str, Any], cell_records: Sequence[Mapping[str, Any]], n: int
) -> str | None:
    """FR-002.39 (baseline), FR-008.15: a live success in a cell under 0.5 x n, or a live failure
    at 0.9 x n or more, is a disagreement."""
    runs = first_n(cell_records, n)
    ok = sum(r["outcome"] == classes.SUCCESS for r in runs)
    if live["outcome"] == classes.SUCCESS and ok < TIER_SUCCESS_UNDER * n:
        return f"live success in a cell at {ok}/{len(runs)}"
    if live["outcome"] != classes.SUCCESS and ok >= TIER_FAILURE_AT * n:
        return f"live failure in a cell at {ok}/{len(runs)}"
    return None


def manual_summary(manual: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for client, doc in manual.items():
        items = doc.get("items", [])
        out[client] = {
            "pass": sum(i.get("result") == "pass" for i in items),
            "fail": sum(i.get("result") == "fail" for i in items),
            "not_run": sum(i.get("result", "not_run") == "not_run" for i in items),
            "blocking": [
                i["id"] for i in items if i.get("result") == "fail" and not i.get("waiver")
            ],
            "unwaived_not_run": [
                i["id"]
                for i in items
                if i.get("result", "not_run") == "not_run" and not i.get("waiver")
            ],
        }
    return out


def release_verdict(
    cells: Sequence[Mapping[str, Any]], tier2_ok: bool, manual: Mapping[str, Any]
) -> tuple[str, list[str]]:
    """FR-002.34: BAR MET only when every required cell passes every criterion, every required
    tier-2 run succeeded and every manual item passed or carries a waiver."""
    reasons = []
    for c in cells:
        if not c.get("required"):
            continue
        bad = {k: v for k, v in c["verdicts"].items() if v != PASS}
        if bad:
            reasons.append(f"{'/'.join(c['key'])}: {bad}")
    reasons.sort(key=lambda s: (NOT_RUN not in s, NOT_MEASURED not in s, s))
    if not tier2_ok:
        reasons.append("tier 2: a required run did not succeed")
    for client, m in manual.items():
        if m["blocking"]:
            reasons.append(f"manual {client}: FAIL without a waiver: {m['blocking']}")
        if m["unwaived_not_run"]:
            reasons.append(f"manual {client}: not run: {m['unwaived_not_run']}")
    return (BAR_MET if not reasons else BAR_NOT_MET), reasons


def summarise(
    label: str,
    records: Sequence[Mapping[str, Any]],
    rejected: Sequence[Mapping[str, Any]],
    bar: Mapping[str, Any],
    goals_approved: bool,
    playbook_of: Mapping[str, str],
    suites: Sequence[str],
    baseline: Sequence[Mapping[str, Any]] = (),
    reference_calls: Mapping[str, int] | None = None,
    live: Sequence[Mapping[str, Any]] = (),
    tier2_ok: bool = True,
    manual: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    if bar.get("schema") != barmod.V2:
        raise classes.Refusal(classes.BAR_V1_NOT_JUDGED, str(bar.get("schema")))
    n = bar["criteria"]["success"]["n"]
    headings = []
    if not goals_approved:
        headings.append("GOALS NOT APPROVED")
    if bar.get("status") != "confirmed" or barmod.provisional(bar):
        headings.append(PROVISIONAL)
    groups: dict[CellKey, list[Mapping[str, Any]]] = {}
    for r in records:
        groups.setdefault(cell_key(r, playbook_of), []).append(r)
    required = {(c["playbook"], c["client"], c["tier"]) for c in bar["cells"]}
    for pb, client, tier in required:
        for surface in ("miassist",):
            groups.setdefault((pb, client, surface, tier), [])
    base_groups: dict[tuple[str, str, str], list[Mapping[str, Any]]] = {}
    for r in baseline:
        k = cell_key(r, playbook_of)
        base_groups.setdefault((k[0], k[1], k[3]), []).append(r)
    live_groups: dict[tuple[str, str], list[Mapping[str, Any]]] = {}
    for r in live:
        k = cell_key(r, playbook_of)
        live_groups.setdefault((k[0], k[1]), []).append(r)
    cells = []
    comparisons = []
    for key, recs in sorted(groups.items()):
        pb, client, surface, tier = key
        cell: dict[str, Any] = {
            "key": list(key),
            "attempts": len(recs),
            "valid": len([r for r in recs if r["outcome"] != classes.INVALID]),
            "required": (pb, client, tier) in required and surface == "miassist",
        }
        ten = first_n(recs, n)
        ok = sum(r["outcome"] == classes.SUCCESS for r in ten)
        cell["successes"] = ok
        z = bar["criteria"]["success"]["z"]
        cell["wilson"] = {"z": z, "interval": wilson(ok, len(ten), z)}
        bars = [r["calls"]["bar_calls"] for r in ten]
        judged = [r["calls"]["bar_calls"] for r in ten if r["outcome"] == classes.SUCCESS]
        cell["calls_median_judged"] = median(judged)
        cell["calls_median_all"] = median(bars)
        cell["successes_counted"] = len(judged)
        cell["flags"] = []
        cell["bar_calls"] = {
            "median": median(bars),
            "min": min(bars) if bars else None,
            "max": max(bars) if bars else None,
        }
        cell["stuck"] = dict(
            sorted(
                {
                    c: sum(1 for r in ten if r.get("cls") == c)
                    for c in {r.get("cls") for r in ten if r.get("cls")}
                }.items()
            )
        )
        cell["invalid"] = [
            {"run_id": r["run_id"], "cls": r.get("cls")}
            for r in recs
            if r["outcome"] == classes.INVALID
        ]
        versions = {json.dumps([r["client"], r["model"], r["apps"]], sort_keys=True) for r in recs}
        cell["versions"] = [json.loads(v) for v in sorted(versions)]
        if surface == "baseline":
            cell["coverage"] = coverage(recs)
            cell["live_recordings"] = len(live_groups.get((pb, client), []))
            if (pb, client) in live_groups:
                cell["live"] = live_row(live_groups[(pb, client)], cell["bar_calls"]["median"])
                cell["live"]["agreement"] = [
                    {"run_id": lr["run_id"], "flag": tier_agreement(lr, recs, n)}
                    for lr in live_groups[(pb, client)]
                ]
        base = base_groups.get((pb, client, tier), [])
        med, basis, survivors = baseline_median(base, (reference_calls or {}).get(pb), n)
        if base and ten:
            why = comparable(ten[0], first_n(base, n)[0]) if first_n(base, n) else None
            comparisons.append(
                {"cell": list(key), "comparable": why is None, "why": why, "baseline_basis": basis}
            )
            if why is not None:
                med = None
        cell["baseline_basis"] = basis
        cell["baseline_survivors"] = survivors
        if base and basis == "baseline_runs" and survivors < FEW_SURVIVORS_UNDER:
            cell["flags"].append(FEW_BASELINE_SURVIVORS)
        cell["verdicts"] = (
            verdicts(recs, bar, med)
            if goals_approved
            else {"success": NO_VERDICT, "calls": NO_VERDICT, "time": NO_VERDICT}
        )
        cells.append(cell)
    man = manual_summary(manual or {})
    if goals_approved:
        verdict, reasons = release_verdict(cells, tier2_ok, man)
    else:
        verdict, reasons = NO_VERDICT, ["the goal set is not approved (FR-002.6)"]
    s_crit, t_crit = bar["criteria"]["success"], bar["criteria"]["first_useful_active"]
    method_rule = (
        f"A cell passes success, and first useful result within {t_crit['seconds']} s of active "
        f"time, when the Wilson lower bound (Brown, Cai and DasGupta 2001, Eq. 4) of its count "
        f"over the first n = {s_crit['n']} valid runs, computed unrounded with z = {s_crit['z']}, "
        f"is at least {s_crit['lower_bound']}. Calls to success is the median bar-calls over "
        "successful runs only (PE-13); the median over all counted runs is shown beside it as "
        f"calls_median_all. A baseline median resting on fewer than {FEW_SURVIVORS_UNDER} "
        "successful runs is flagged few_baseline_survivors; under 3 the reference path is used. "
    )
    summary = {
        "schema": "miassist.eval-report/v1",
        "method_rule": method_rule,
        "bar_schema": bar["schema"],
        "fixes": list(FIXES),
        "criteria_status": {c: barmod.status_of(bar, c) for c in barmod.CRITERIA},
        # 008 FR-008.21: each criterion's thresholds with their source, read from the register.
        "criteria_sources": register.criterion_sources(bar),
        "label": label,
        "generated_utc": datetime.now(UTC).isoformat(),
        "headings": headings,
        "verdict": verdict,
        "reasons": reasons,
        "cells": cells,
        "rejected": list(rejected),
        "comparisons": comparisons,
        "manual": man,
        "suites": list(suites),
    }
    schemas.validate("eval-report", summary)
    return summary


def render(summary: Mapping[str, Any]) -> str:
    """REPORT.md from summary.json only (TD-8). Times in ET."""
    when = datetime.fromisoformat(summary["generated_utc"])
    lines = [f"# Evaluation report {summary['label']}", ""]
    lines += [f"**{h}**" for h in summary["headings"]]
    sources = summary.get("criteria_sources", {})
    for name, status in summary.get("criteria_status", {}).items():
        lines.append(f"- criterion {name}: {status}")
        lines += [f"  - {line}" for line in sources.get(name, [])]
    lines += ["", f"Generated {to_et(when)}. Verdict: **{summary['verdict']}**", ""]
    for reason in summary.get("reasons", []):
        lines.append(f"- {reason}")
    lines += [
        "",
        "| Cell | Attempts | Valid | Successes | Bar-calls median | Success | Calls | Time |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for c in summary["cells"]:
        v = c["verdicts"]
        lines.append(
            f"| {' / '.join(c['key'])} | {c['attempts']} | {c['valid']} | {c['successes']} | "
            f"{c['bar_calls']['median']} | {v['success']} | {v['calls']} | {v['time']} |"
        )
        if "coverage" in c:
            cov = c["coverage"]
            lines.append(
                f"|  coverage {cov['coverage']} {cov['flag'] or ''} | | | "
                f"{cov['success_off_recording_as_failure']} / "
                f"{cov['success_on_recording_only']} | off-recording {cov['off_recording']} | | | |"
            )
    if summary["rejected"]:
        lines += ["", "## Rejected runs", ""]
        lines += [f"- {r['run_id']}: {r['reason']}" for r in summary["rejected"]]
    lines += [
        "",
        "## Method",
        "",
        "Tier 1 replays recorded app answers: it measures the server under test against the "
        "recording, not against today's apps. A cassette miss is a failure on the miAssist "
        "surface; the baseline shows its coverage beside two success figures. Comparisons are "
        "made only within one tier, client, served model and goal set. "
        + summary.get("method_rule", "")
        + "Doctoring is detectable for cassette "
        "files (manifest and append-only index) and run artifacts (hashes in each record), not "
        "for a record rewritten together with its artifacts before commit.",
        "",
    ]
    return "\n".join(lines)


def write(out_dir: Path, summary: Mapping[str, Any]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
    (out_dir / "REPORT.md").write_text(render(summary))


#: The ENH-018 fixes a report is judged under (008 FR-008.20): the Wilson rule unrounded, bar v2.
FIXES = ("ENH-018/008/F10",)


def stale_reports(reports_root: Path) -> list[str]:
    """Report directories whose summary has no ``bar_schema``: judged under bar v1, before
    ENH-018/008/F10 (008 FR-008.20). ``publish`` refuses each of them."""
    out = []
    for path in sorted(reports_root.glob("*/summary.json")):
        try:
            summary = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if isinstance(summary, dict) and not summary.get("bar_schema"):
            out.append(path.parent.name)
    return out


#: The publication allow-list (FR-002.47, M14): figures only.
PUBLISH_FIELDS = {
    "top": ("schema", "bar_schema", "label", "generated_utc", "headings", "verdict"),
    "cell": (
        "key",
        "attempts",
        "valid",
        "successes",
        "bar_calls",
        "stuck",
        "verdicts",
        "baseline_basis",
        "versions",
        "calls_median_judged",
        "calls_median_all",
        "successes_counted",
        "baseline_survivors",
    ),
}


def publish(summary: Mapping[str, Any]) -> dict[str, Any]:
    """Figures only (FR-002.47). A summary without ``bar_schema`` was judged under bar v1, before
    008/F10, and is refused (FR-008.20)."""
    if not summary.get("bar_schema"):
        raise classes.Refusal(classes.REPORT_BAR_V1, str(summary.get("label")))
    out = {k: summary[k] for k in PUBLISH_FIELDS["top"] if k in summary}
    out["cells"] = [{k: c[k] for k in PUBLISH_FIELDS["cell"] if k in c} for c in summary["cells"]]
    return out
