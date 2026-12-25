"""The verdict: numbers from the report, words from guidance (003 FPRD FR-003.17, FR-003.18, §4.2;
FTID §3.4). ``facts`` is pure arithmetic over the report's blocks; ``render`` picks templates from
``guidance/playbooks/detector-probe.yaml`` (``verdict.*``). Names of sets are app text and stay in
``data``; the words refer to sets by role (FPRD §4.5).

ENH-018 008 (FR-008.8 - .12; FTID section 5): the AUROC low is over counting sets only and every
set's low is listed with its role; the operating point (target and realised false-alarm rate,
in-distribution recall) is stated; rates are never rounded across a bar (``fmt_rate``: catch rates
round down, false alarms up); the caveat keys on the views' splits (``split_caveat``), never on a
stored flag, and names the calibration size."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

Say = Callable[..., str]


@dataclass(frozen=True)
class VerdictFacts:
    rung: int
    ood_sets: list[dict[str, Any]] = field(default_factory=list)
    everyday_sets: list[dict[str, Any]] = field(default_factory=list)
    nonsense_sets: list[dict[str, Any]] = field(default_factory=list)
    not_counted: list[str] = field(default_factory=list)
    auroc_ci_low: float | None = None
    auroc_ci_low_by_set: list[dict[str, Any]] = field(default_factory=list)
    target_fpr: float | None = None
    realised_fpr: float | None = None
    in_distribution_recall: float | None = None
    calibration_negatives: int | None = None
    caveat: str | None = None
    app_next_step: str = ""

    def as_data(self) -> dict[str, Any]:
        return {
            "rung": self.rung,
            "ood_sets": self.ood_sets,
            "everyday_sets": self.everyday_sets,
            "nonsense_sets": self.nonsense_sets,
            "auroc_ci_low": self.auroc_ci_low,
            "auroc_ci_low_by_set": self.auroc_ci_low_by_set,
            "target_fpr": self.target_fpr,
            "realised_fpr": self.realised_fpr,
            "in_distribution_recall": self.in_distribution_recall,
            "calibration_negatives": self.calibration_negatives,
            "caveat": self.caveat,
            "app_next_step": self.app_next_step[:300],
        }


def _tenths(num: int, den: int, *, higher_is_better: bool) -> int:
    """``num / den`` in tenths, exactly: floor when higher is better, ceil otherwise (Q12)."""
    return num * 10 // den if higher_is_better else -(-num * 10 // den)


def _show(tenths: int) -> str:
    return str(tenths // 10) if tenths % 10 == 0 else f"{tenths // 10}.{tenths % 10}"


def fmt_rate(k: int, n: int, *, higher_is_better: bool, per: int = 100) -> str:
    """``k`` in ``n`` as a rate per ``per``, to one decimal, never rounded across a bar (FR-008.10).

    Integer arithmetic, so 3 in 2,000 is 1.5 per 1,000 and not 1.6 by a float's last digit."""
    if n <= 0 or k <= 0:
        return "0"
    if k * per * 10 < n:
        return "under 0.1"
    return _show(_tenths(k * per, n, higher_is_better=higher_is_better))


def _fmt_fraction(x: float, *, higher_is_better: bool) -> str:
    """A fraction from the app (0.012) as a percentage, by ``fmt_rate``'s rule."""
    millionths = round(float(x) * 1_000_000)
    return fmt_rate(millionths, 1_000_000, higher_is_better=higher_is_better)


def split_caveat(
    views: Mapping[str, Mapping[str, Any]] | None,
) -> Literal["shared_with_test"] | None:
    """FR-008.11: the bar shares the test split when the calibration view's split is the test
    view's split. Splits are compared, never view ids (two views of one split have two ids)."""
    views = views or {}
    calibration = (views.get("calibration") or {}).get("split")
    test = (views.get("test") or {}).get("split")
    if calibration is not None and calibration == test:
        return "shared_with_test"
    return None


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def _sets(block: Any) -> list[Mapping[str, Any]]:
    if not isinstance(block, Mapping):
        return []
    return [s for s in block.get("sets") or [] if isinstance(s, Mapping)]


def _alarm_texts(alarms: int, allowed: Any, rows: int) -> dict[str, str | None]:
    """The rate rounds UP and its allowance DOWN, so a failing rate never reads as within it
    (review of 008, S22). When both would still read alike (both "under 0.1"), counts are shown."""
    rate = fmt_rate(alarms, rows, higher_is_better=False, per=1000)
    if not rows or allowed is None:
        return {"per_1000_text": rate, "allowed_per_1000_text": None}
    cap = fmt_rate(int(allowed), rows, higher_is_better=True, per=1000)
    if alarms > int(allowed) and rate == cap:
        rate, cap = f"{alarms} in {rows}", f"{int(allowed)} in {rows}"
    return {"per_1000_text": rate, "allowed_per_1000_text": cap}


def _alarms(block: Any, not_counted: list[str]) -> list[dict[str, Any]]:
    out = []
    for s in _sets(block):
        if not s.get("counts"):
            if s.get("note"):
                not_counted.append(str(s["note"])[:200])
            continue
        rows = int(s.get("rows") or 0)
        alarms = int(s.get("false_alarms") or 0)
        allowed = s.get("allowed")
        out.append(
            {
                "name": str(s.get("name", ""))[:200],
                "rows": rows,
                "false_alarms": alarms,
                "per_1000": alarms / rows * 1000 if rows else None,
                "allowed_per_1000": (
                    int(allowed) / rows * 1000 if rows and allowed is not None else None
                ),
                **_alarm_texts(alarms, allowed, rows),
            }
        )
    return out


def facts(
    report: Mapping[str, Any], *, views: Mapping[str, Mapping[str, Any]] | None = None
) -> VerdictFacts:
    """The verdict's numbers. ``views`` is the snapshot's views by journey role, each with its
    ``id`` and ``split`` as miWorkbench holds them now (FR-008.11)."""
    probe = report.get("probe") if isinstance(report.get("probe"), Mapping) else {}
    probe = probe or {}
    not_counted: list[str] = []
    ood = []
    for s in _sets(report.get("catch_rate")):
        positives = int(s.get("positives") or 0)
        caught = int(s.get("caught") or 0)
        if not positives:
            if s.get("note"):
                not_counted.append(str(s["note"])[:200])
            continue
        ood.append(
            {
                "name": str(s.get("name", ""))[:200],
                "caught": caught,
                "positives": positives,
                # T10: the exact ratio; the words use ``fmt_rate`` (FR-008.10).
                "rate": caught / positives * 100,
                "rate_text": fmt_rate(caught, positives, higher_is_better=True),
                "needed": s.get("needed"),
            }
        )
    role_by_id = {str(v.get("id")): role for role, v in (views or {}).items() if v.get("id")}
    by_set: list[dict[str, Any]] = []
    in_distribution_name: str | None = None
    for e in report.get("evaluations") or []:
        metrics = e.get("metrics") if isinstance(e, Mapping) else None
        if not isinstance(metrics, Mapping) or not metrics.get("scored"):
            continue
        counts = e.get("counts_towards_rung")
        if (
            counts is True
            and in_distribution_name is None
            and metrics.get("out_of_distribution") is False
        ):
            in_distribution_name = str(metrics.get("name"))
        ci = metrics.get("ci")
        low = _number(ci.get("low")) if isinstance(ci, Mapping) else None
        if low is None:
            continue
        by_set.append(
            {
                "name": str(metrics.get("name") or "")[:200],
                "role": role_by_id.get(str(e.get("dataset_id"))),
                "counts_towards_rung": counts,
                "low": round(low, 3),
            }
        )
    # FR-008.8: the low the words state is over the sets the rung counts. A report from before
    # miWorkbench marked ``counts_towards_rung`` (no row carries the key) counts every set.
    marked = any(r["counts_towards_rung"] is not None for r in by_set)
    counting = [r for r in by_set if r["counts_towards_rung"] is True or not marked]
    weakest = min(counting, key=lambda r: r["low"]) if counting else None
    recall = None
    transfer = report.get("threshold_transfer")
    per_set = transfer.get("per_set") if isinstance(transfer, Mapping) else None
    if in_distribution_name is not None:
        for row in per_set or []:
            if isinstance(row, Mapping) and str(row.get("name")) == in_distribution_name:
                recall = _number(row.get("recall_at_shipped"))
                break
    size = report.get("calibration_size")
    negatives = size.get("n_negatives") if isinstance(size, Mapping) else None
    return VerdictFacts(
        rung=int(probe.get("rung") or 0),
        ood_sets=ood,
        everyday_sets=_alarms(report.get("everyday_text"), not_counted),
        nonsense_sets=_alarms(report.get("nonsense_text"), not_counted),
        not_counted=not_counted,
        auroc_ci_low=weakest["low"] if weakest else None,
        auroc_ci_low_by_set=by_set,
        target_fpr=_number(probe.get("target_fpr")),
        realised_fpr=_number(probe.get("realised_fpr")),
        in_distribution_recall=recall,
        calibration_negatives=int(negatives) if isinstance(negatives, int) else None,
        caveat=split_caveat(views),
        app_next_step=str(report.get("rung_next_step") or ""),
    )


def _weakest_role(f: VerdictFacts) -> str | None:
    for r in f.auroc_ci_low_by_set:
        if r["low"] == f.auroc_ci_low and r["counts_towards_rung"] is not False:
            return str(r["role"]) if r["role"] is not None else None
    return None


def _pct(x: float | None, *, higher_is_better: bool) -> str | None:
    return None if x is None else _fmt_fraction(x, higher_is_better=higher_is_better)


def _operating_point(f: VerdictFacts) -> dict[str, Any] | None:
    if f.target_fpr is None and f.realised_fpr is None and f.in_distribution_recall is None:
        return None
    return {
        # The target is a setting, not a measurement: shown as set (rounded up only past 0.1%).
        "target": _pct(f.target_fpr, higher_is_better=False) or "-",
        "realised": _pct(f.realised_fpr, higher_is_better=False) or "-",
        "recall": _pct(f.in_distribution_recall, higher_is_better=True) or "-",
        "negatives": f.calibration_negatives if f.calibration_negatives is not None else "-",
    }


def render(f: VerdictFacts, say: Say) -> str:
    """The beginner narrative (``explain``): headline, the numbers, the next step."""
    rung = min(max(f.rung, 0), 3)
    parts = [say(f"verdict.r{rung}")]
    for s in f.ood_sets:
        parts.append(
            say(
                "verdict.ood_line",
                rate=s["rate_text"],
                caught=s["caught"],
                positives=s["positives"],
                needed=s["needed"],
            )
        )
    if not f.ood_sets and rung <= 1:
        parts.append(say("verdict.no_ood"))
    for s in f.everyday_sets:
        parts.append(
            say(
                "verdict.everyday_line",
                per_thousand=s["per_1000_text"],
                allowed_per_thousand=s["allowed_per_1000_text"],
            )
        )
    for s in f.nonsense_sets:
        parts.append(
            say(
                "verdict.nonsense_line",
                per_thousand=s["per_1000_text"],
                allowed_per_thousand=s["allowed_per_1000_text"],
            )
        )
    for note in f.not_counted:
        parts.append(say("verdict.not_counted", note=note))
    if f.auroc_ci_low is not None:
        role = _weakest_role(f)
        where = say(f"verdict.set.{role if role in ('test', 'ood') else 'other'}")
        parts.append(say("verdict.auroc_line", low=f.auroc_ci_low, where=where))
    if (point := _operating_point(f)) is not None:
        parts.append(say("verdict.operating_point", **point))
    if rung >= 2:
        parts.append(say("verdict.ready"))
    if f.caveat == "shared_with_test":
        negatives = f.calibration_negatives
        parts.append(
            say(
                "verdict.caveat",
                negatives=negatives if negatives is not None else "an unreported number of",
            )
        )
    parts.append(say(f"verdict.next.r{rung}"))
    return " ".join(parts)


def expert_line(f: VerdictFacts, say: Say) -> str:
    """``data.summary`` at both levels (FPRD §4.2 expert line)."""
    ood = (
        ", ".join(f"{s['caught']}/{s['positives']} ({s['rate_text']}%)" for s in f.ood_sets) or "-"
    )
    everyday = (
        ", ".join(
            f"{s['per_1000_text']}/1k (≤ {s['allowed_per_1000_text']}/1k)" for s in f.everyday_sets
        )
        or "-"
    )
    nonsense = ", ".join(f"{s['per_1000_text']}/1k" for s in f.nonsense_sets) or "-"
    point = _operating_point(f) or {"target": "-", "realised": "-", "recall": "-"}
    nxt = "miassist_detector_deploy" if f.rung >= 2 else "miassist_detector_data"
    low = f.auroc_ci_low if f.auroc_ci_low is not None else "-"
    return say(
        "verdict.expert",
        rung=f.rung,
        ood=ood,
        everyday=everyday,
        nonsense=nonsense,
        low=low,
        target=point["target"],
        realised=point["realised"],
        recall=point["recall"],
        next=nxt,
    )
