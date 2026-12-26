from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

from config import BASE_DIR, STATIC_DIR, TIERS
from db import (
    get_curated_items,
    get_latest_completed_run,
    get_raw_candidates,
    get_runs,
    init_db,
)
from guide_generator import generate_implementation_guide
from llm_client import get_model_summary

DOCS_DIR = BASE_DIR / "docs"


def export_static_site(max_runs: int = 8) -> dict:
    """Export SQLite curation data + implementation guides into docs/data.json for GitHub Pages."""
    init_db()
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    (DOCS_DIR / ".nojekyll").write_text("", encoding="utf-8")

    # Copy shared stylesheet from static/
    shutil.copy2(STATIC_DIR / "styles.css", DOCS_DIR / "styles.css")

    all_runs = [r for r in get_runs(limit=max_runs) if r["status"] == "completed"]
    current_run = get_latest_completed_run()

    # Reuse previously exported guides from docs/data.json (important in GitHub Actions where DB is fresh)
    out_file = DOCS_DIR / "data.json"
    guides_map = {}
    if out_file.exists():
        try:
            prev_payload = json.loads(out_file.read_text(encoding="utf-8"))
            guides_map = dict(prev_payload.get("guides") or {})
        except Exception:
            guides_map = {}

    runs_payload = []
    for run in all_runs:
        rid = run["id"]
        items = get_curated_items(rid)
        raw = get_raw_candidates(rid)
        for it in items:
            key = it["item_key"]
            if key in guides_map:
                continue
            try:
                # Generate LLM guides for S-Pick/A-Featured using fast BASIC model;
                # use instant structured guide for B-Watchlist/Hold to keep workflow under ~2 min.
                use_llm = it.get("tier") in ("S-Pick", "A-Featured")
                guides_map[key] = generate_implementation_guide(
                    key, force_refresh=False, use_llm=use_llm
                )
            except Exception as exc:
                print(f"[Export] Guide skipped for {key}: {exc}")
        runs_payload.append(
            {
                "run": run,
                "items": items,
                "raw_candidates": raw,
            }
        )

    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "current_run_id": current_run["id"] if current_run else None,
        "tiers": TIERS,
        "models": get_model_summary(),
        "runs_data": runs_payload,
        "guides": guides_map,
    }

    out_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"[Export] docs/data.json 생성 완료 "
        f"(실행 이력 {len(runs_payload)}건, 가이드 {len(guides_map)}건)"
    )
    return payload


if __name__ == "__main__":
    export_static_site()
