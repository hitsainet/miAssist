"""The values of answer fields a vendored contract types as plain strings (ENH-013 006-2).

An ``AnswerEnum`` row with ``untyped`` set reads a field the producer's contract leaves as a
``string``: the contract cannot hold ``src/``'s constants there. These are the producer's own
values for each such field, recorded here so the T0 suite holds the row's mode against them
(``tests/contract/test_answer_enums.py``), and pinned to the producer's code in its own interpreter
at miAssist's snapshot commit by ``tests/cross_repo/test_untyped_enums_live.py``. A producer that
adds a value turns the cross-repo test red; one that types the field turns the T0 test red.

Keyed by ``(app, route, pointer)``, as the row names them; each value tuple is in the producer's
order, with where it is read in the producer.

Train M-4 (2026-11-29, ET) moved four rows out: miDataworks' check outcome, journey step and token tier
(its revision 3, train CL) and miForge's approval ``status`` (its revision 6) are now enumerated by
their contracts, so their rows are held to the contract's ``enum`` like any other. Only
miWorkbench's two remained until the ENH-015 re-pin (2026-12-02): its revision 6 (d23398446)
enumerates both, so the table is empty; a producer that drops an enum must add its row back.
"""

from __future__ import annotations

from typing import Final

#: ``(app, route, pointer)`` -> ``(where in the producer, the values)``; the values are None when the
#: producer keeps no enumerated set (``where`` then says so, and the row waits on the producer).
UNTYPED_VALUES: Final[dict[tuple[str, str, str], tuple[str, tuple[str, ...] | None]]] = {}
