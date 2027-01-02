"""The threshold-register scan (008 FR-008.21; FTID section 8), shared by both registers' tests:
every module-level assignment whose value is a literal holding a number (a number, or a tuple,
list, set or dict of them) must be registered. Numbers inside calls or subscripts are not
thresholds (``Path(__file__).parents[1]``)."""

from __future__ import annotations

import ast
from pathlib import Path


def _numbers(node: ast.AST) -> list[tuple[str | None, object]]:
    if isinstance(node, ast.Constant):
        v = node.value
        ok = isinstance(v, (int, float)) and not isinstance(v, bool)
        return [(None, v)] if ok else []
    if isinstance(node, ast.UnaryOp):
        return _numbers(node.operand)
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        return [x for e in node.elts for x in _numbers(e)]
    if isinstance(node, ast.Dict):
        out: list[tuple[str | None, object]] = []
        for k, v in zip(node.keys, node.values, strict=True):
            key = k.value if isinstance(k, ast.Constant) and isinstance(k.value, str) else None
            out += [(key, n) for _, n in _numbers(v)]
        return out
    return []


def numeric_constants(path: Path) -> dict[str, list[str | None]]:
    """``{attribute: [dict keys holding numbers, or None for the value itself]}``."""
    out: dict[str, list[str | None]] = {}
    for stmt in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
            target, value = stmt.targets[0], stmt.value
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            target, value = stmt.target, stmt.value
        else:
            continue
        if not isinstance(target, ast.Name):
            continue
        found = _numbers(value)
        if found:
            out[target.id] = [k for k, _ in found]
    return out
