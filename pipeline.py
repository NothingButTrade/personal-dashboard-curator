from __future__ import annotations

import threading
from datetime import datetime
from typing import Any

from agents.editor_agent import run_editor_agent
from agents.github_agent import run_github_agent
from agents.template_agent import run_template_agent
from config import BASIC_LLM_MODEL, EDITOR_LLM_MODEL, EDITOR_THINKING_LEVEL
from db import (
    create_run,
    finish_run,
    init_db,
    save_curated_items,
    save_raw_candidates,
)
from llm_client import is_llm_configured

_lock = threading.Lock()
_status: dict[str, Any] = {
    "running": False,
    "message": "대기 중",
    "last_run_id": None,
    "last_error": "",
    "updated_at": "",
}


def get_pipeline_status() -> dict[str, Any]:
    return dict(_status)


def _set_status(message: str, running: bool = True, error: str = "", run_id: int | None = None) -> None:
    _status["running"] = running
    _status["message"] = message
    _status["last_error"] = error
    _status["updated_at"] = datetime.now().isoformat(timespec="seconds")
    if run_id is not None:
        _status["last_run_id"] = run_id
    print(f"[Pipeline] {message}")


def run_weekly_pipeline() -> dict[str, Any]:
    if not _lock.acquire(blocking=False):
        return {"started": False, "message": "이미 크롤링 파이프라인이 실행 중입니다."}

    init_db()
    now = datetime.now()
    week_label = f"{now.year}-W{now.isocalendar()[1]:02d}"
    mode = "llm" if is_llm_configured() else "heuristic"
    run_id = create_run(
        week_label=week_label,
        basic_model=BASIC_LLM_MODEL,
        editor_model=EDITOR_LLM_MODEL,
        editor_thinking_level=EDITOR_THINKING_LEVEL,
        mode=mode,
    )

    try:
        _set_status("주간 크롤링 파이프라인 시작...", running=True, run_id=run_id)

        # Agent 1: GitHub
        agent1_items = run_github_agent(progress_cb=lambda m: _set_status(m, running=True))

        # Agent 2: Workflow & Template Galleries
        agent2_items = run_template_agent(progress_cb=lambda m: _set_status(m, running=True))

        # Save raw evaluations from both agents
        save_raw_candidates(run_id, agent1_items + agent2_items)

        # Editor Agent: Critical review & final placement
        curated, headline = run_editor_agent(
            agent1_items=agent1_items,
            agent2_items=agent2_items,
            progress_cb=lambda m: _set_status(m, running=True),
        )
        save_curated_items(run_id, curated)

        finish_run(
            run_id=run_id,
            status="completed",
            agent1_count=len(agent1_items),
            agent2_count=len(agent2_items),
            curated_count=len(curated),
            summary=headline,
        )
        _set_status(
            f"완료! Agent 1({len(agent1_items)}건) + Agent 2({len(agent2_items)}건) → 최종 큐레이션 {len(curated)}건",
            running=False,
            run_id=run_id,
        )
        return {
            "started": True,
            "run_id": run_id,
            "agent1_count": len(agent1_items),
            "agent2_count": len(agent2_items),
            "curated_count": len(curated),
            "summary": headline,
        }
    except Exception as exc:
        finish_run(run_id=run_id, status="failed", error=str(exc))
        _set_status(f"오류 발생: {exc}", running=False, error=str(exc), run_id=run_id)
        return {"started": True, "run_id": run_id, "error": str(exc)}
    finally:
        _lock.release()


def trigger_pipeline_async() -> dict[str, Any]:
    if _status["running"]:
        return {"started": False, "message": "이미 크롤링 파이프라인이 실행 중입니다."}
    t = threading.Thread(target=run_weekly_pipeline, daemon=True)
    t.start()
    return {"started": True, "message": "백그라운드에서 주간 크롤링 에이전트를 시작했습니다."}
