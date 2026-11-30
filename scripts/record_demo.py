"""Record (or verify) the demo cassettes: every demo prospect plus the clicks you'll make on camera.

    AS_OF=2026-11-30 python scripts/record_demo.py            # record live (fills data/demo_cassettes/)
    AS_OF=2026-11-30 python scripts/record_demo.py --verify   # replay only; fails on any cache miss

Replay needs the same AS_OF as the recording: prompts embed the date (D10). In the app, set
CACHE_DIR=data/demo_cassettes, LLM_CACHE=replay and the same AS_OF to demo with zero network/API risk.
Note: a regenerate instruction you didn't record here is a cache miss in replay mode.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

ap = argparse.ArgumentParser()
ap.add_argument("--verify", action="store_true", help="replay only (no API calls); fail on any cache miss")
args = ap.parse_args()

if not os.getenv("AS_OF"):
    sys.exit("Set AS_OF=YYYY-MM-DD (the same date you'll replay with).")
os.environ.setdefault("CACHE_DIR", str(ROOT / "data" / "demo_cassettes"))
os.environ["LLM_CACHE"] = "replay" if args.verify else "auto"
os.environ["DB_PATH"] = str(Path(tempfile.mkdtemp()) / "record.db")

from app.config import get_settings
from app.db import DB
from app.events import EventBus
from app.pipeline import STAGE_INDEX, Orchestrator

# The on-camera clicks: (demo id, action, payload)
FOLLOW_UPS = [
    ("ec1_wrong_job", "resolve", "use_input"),
    ("ec1_unverifiable", "resolve", "use_input"),
    ("happy_path", "regenerate", {"instruction": "shorter, less formal"}),
    ("happy_path", "regenerate", {"hook_index": 0}),
]


async def main() -> int:
    s = get_settings()
    db, orch = DB(s.db_path), Orchestrator(DB(s.db_path), EventBus(), s)
    orch.db = db
    demos = yaml.safe_load(s.demo_prospects_path.read_text())
    mode = "VERIFY (replay only)" if args.verify else "RECORD (live)"
    print(f"{mode} · AS_OF={s.as_of} · cassettes → {s.cache_dir}\n")

    ids, failures = {}, 0

    async def show(label: str, run_id: str) -> None:
        nonlocal failures
        r = db.get_run(run_id)
        flags = sorted({f["code"] for f in r["state"]["flags"]})
        bad = r["status"] == "failed"
        failures += bad
        print(
            f"{'✗' if bad else '✓'} {label:42} {r['status']:16} {flags}"
            + (f"\n    {r['error']}" if bad else "")
        )

    for d in demos:
        ids[d["id"]] = db.create_run(d["prospect"], s.llm_provider)
        await orch.execute(ids[d["id"]])
        await show(d["id"], ids[d["id"]])

    for did, action, payload in FOLLOW_UPS:
        rid = ids[did]
        run = db.get_run(rid)
        state = run["state"]
        if action == "resolve":
            if run["status"] != "needs_input":
                print(f"- {did} didn't pause this time ({run['status']}); skipping 'proceed anyway'")
                continue
            state["resolution_choice"] = payload
            start = run["resume_index"]
        else:
            if run["status"] != "awaiting_review":
                print(f"- {did} is {run['status']}; skipping regenerate")
                continue
            alts = (state.get("hook_choice") or {}).get("alternatives") or []
            if "hook_index" in payload:
                if not alts:
                    print(f"- {did}: no alternative angle offered; skipping")
                    continue
                state["forced_hook_index"] = payload["hook_index"]
                start = STAGE_INDEX["hook"]
            else:
                state["draft_instruction"] = payload["instruction"]
                start = STAGE_INDEX["draft"]
        db.update_run(rid, state=state)
        await orch.execute(rid, start=start)
        await show(f"{did} → {action} {payload}", rid)

    n = len(list(Path(s.cache_dir).glob("*.json")))
    print(f"\n{n} cassette files in {s.cache_dir}" + (f" · {failures} FAILED" if failures else " · all good"))
    return 1 if failures else 0


sys.exit(asyncio.run(main()))
