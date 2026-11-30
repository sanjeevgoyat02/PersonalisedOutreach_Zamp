"""Run the demo prospects (config/demo_prospects.yaml) through the live pipeline and print a compact
report: the console view of the process, and demo rehearsal. Every run does real research.

    python scripts/run_demo.py                       # every demo prospect
    python scripts/run_demo.py --only happy_path     # one of them
    python scripts/run_demo.py --prospect '{"full_name":"...","company":"...","title":"..."}'
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
os.environ.setdefault("DB_PATH", str(Path(tempfile.gettempdir()) / "hookline_demo.db"))

from app.config import get_settings
from app.db import DB
from app.events import EventBus
from app.pipeline import Orchestrator


async def run_one(
    orch: Orchestrator, db: DB, provider: str, prospect: dict, label: str, expect: str = ""
) -> None:
    run_id = db.create_run(prospect, provider)
    await orch.execute(run_id)
    r = db.get_run(run_id)
    st = r["state"]
    print(f"\n━━ {label}  →  {r['status'].upper()}  ({(r['duration_ms'] or 0) / 1000:.1f}s)")
    if expect:
        print(f"   expected: {expect}")
    for name, rec in st["stages"].items():
        print(f"   {name:9} {rec['status']:11} {rec['summary']}")
    for f in st["flags"]:
        print(f"   ⚑ {f['code']}: {f['message']}")
    if d := st.get("draft"):
        print("   ── draft ──")
        print("   Subject:", d["subject_lines"][0])
        print("   " + d["body"].replace("\n", "\n   "))
    if r["error"]:
        print("   ERROR:", r["error"])


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="demo prospect id")
    ap.add_argument("--prospect", help='JSON, e.g. \'{"full_name":"...","company":"..."}\'')
    args = ap.parse_args()

    s = get_settings()
    db = DB(s.db_path)
    orch = Orchestrator(db, EventBus(), s)
    if args.prospect:
        await run_one(orch, db, s.llm_provider, json.loads(args.prospect), "custom prospect")
        return
    for demo in yaml.safe_load(s.demo_prospects_path.read_text()) or []:
        if args.only and demo["id"] != args.only:
            continue
        await run_one(orch, db, s.llm_provider, demo["prospect"], demo["label"], demo.get("expect", ""))


if __name__ == "__main__":
    asyncio.run(main())
