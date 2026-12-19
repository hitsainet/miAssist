"""ENH-012 O3: an end-to-end dry run of the evaluation chain with a LOCAL model, no spend.

    python -m scripts.local_dry_run [--base-url http://<lan-host>/v1 --model <id>] [--runs N]
                                    [--sut miassist]

Without ``--base-url`` the agent is ``miassist_eval.fake_model`` (no GPU, no network). With it, the
agent is a model on the operator's own network (miServer's OpenAI-compatible API); a hosted host is
refused ``hosted_endpoint_refused`` before any request. The server under test is the harness's stub
MCP server and the app answers come from a hand-written fixture take (``tests/support/suites.py``),
so this proves the CHAIN (driver, server under test, replay, tap, scoring, records), not miAssist.
With ``--sut miassist`` the server under test is Core's real server (FTASKS 5.3,
``sut.miassist_factory``) against the same fixture take: the agent sees miAssist's real tool list,
and app calls the take does not hold are recorded as misses. Real runs over approved takes use
``python -m miassist_eval run --client local_openai --take GOAL=DIR``.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import tempfile
from pathlib import Path

from miassist_eval import sut as sut_factories
from miassist_eval.drivers.local_openai import LocalOpenAIDriver
from miassist_eval.fake_model import FakeModel
from miassist_eval.servers import serve
from tests.support import suites


async def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url")
    ap.add_argument("--model", default="fake-local-model")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--out")
    ap.add_argument("--sut", choices=["stub", "miassist"], default="stub")
    args = ap.parse_args(argv)
    out = Path(args.out or tempfile.mkdtemp(prefix="o3-dry-"))
    listener = None
    base = args.base_url
    if base is None:
        fake = FakeModel([(s.tool, s.arguments) for s in suites.DATASET_STEPS])
        listener = await serve(fake.app())
        base = f"{listener.url}/v1"
    try:
        factory = sut_factories.miassist_factory() if args.sut == "miassist" else None
        s = suites.suite(out, client="local_openai", said=None, runs=args.runs, sut=factory)
        s.say = print
        s.plan.tier = "1b"
        s.driver = LocalOpenAIDriver(base_url=base, model=args.model)
        result = await s.run()
    finally:
        if listener is not None:
            await listener.stop()
    if result.refused is not None:
        print(f"REFUSED {result.refused}")
        return 2
    summary = [
        {
            "run_id": r["run_id"],
            "outcome": r["outcome"],
            "cls": r["cls"],
            "calls": r["calls"]["total"],
            "tokens_in": r["tokens"]["input"],
            "tokens_out": r["tokens"]["output"],
            "model_served": r["model"]["served"],
        }
        for r in result.records
    ]
    print(
        json.dumps(
            {"suite": result.suite_id, "out": str(result.out_dir), "runs": summary}, indent=1
        )
    )
    return 0 if all(r["outcome"] == "success" for r in result.records) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
