"""miDataworks' publish refusal for a Hub token that cannot write (ENH-013 006-2, FR-006.7).

Run in miDataworks' own interpreter on a ``git archive``: ``python -I -B <this> <archive backend>``.
Runs the publish job, ``publish_job.run_publish``, for one publish whose stored token is read-only
(the Hub stub's ``whoami_scope`` answers ``read``), with a stub session (``get``, ``commit``,
``rollback``) and the check inputs reduced to the token scope (``assemble`` stubbed; the real
``evaluate_checks`` is replaced by the real ``c2_token`` alone, so only C-2 can refuse). The job's
own check gate (``push_allowed``) stops it, and the code it records on the publish row is printed
with the status of the read that carries it (``GET /api/v1/publishes``, 200), when C-2 is among
the refused checks of ``error.details.checks``.
"""

import json
import os
import sys
from types import SimpleNamespace

from cryptography.fernet import Fernet

# Placeholder settings for IMPORTING miDataworks (never to connect), as scripts/snapshot_openapi.py.
os.environ.setdefault("SETTINGS_ENCRYPTION_KEY", Fernet.generate_key().decode())
sys.path.insert(0, sys.argv[1])

from src.models.publish import Publish, PublishBuild
from src.models.version import Version
from src.services.publishing import checks, publish_job
from src.services.publishing.hub_plan import RepoState

pub = SimpleNamespace(
    id="pub_x", repo_id="o/d", requested_visibility="private", build_id="b", version_id="v"
)
rows = {
    Publish: pub,
    PublishBuild: SimpleNamespace(files=[], projection={"label_column": "label"}),
    Version: SimpleNamespace(
        splits=[]
    ),  # 026 FR-026.27: refuse_heldout_unlabelled reads the splits
}


class Session:
    def get(self, model, key, populate_existing=False):
        return rows[model]

    def commit(self):
        pass

    def rollback(self):
        pass


class Hub:
    def whoami_scope(self, repo_id):
        return "read"

    def read_state(self, repo_id):
        return RepoState(False, None, None)


publish_job.assemble = lambda session, version, **kw: SimpleNamespace(
    inputs=SimpleNamespace(token_scope=kw["token_scope"])
)
publish_job.evaluate_checks = lambda inputs: [checks.c2_token(inputs)]
done = publish_job.run_publish(
    Session(), "pub_x", Hub(), cancel_requested=lambda: False, progress=lambda *_: None
)
found = []
error = pub.error or {}
refused = [c for c in error.get("details", {}).get("checks", []) if c["outcome"] == "refused"]
if pub.status == "refused" and any(c["check"] == "C-2" for c in refused):
    found.append([error["code"], 200])
print(json.dumps(found))
