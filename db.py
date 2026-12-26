from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from config import DB_PATH


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


@contextmanager
def get_conn():
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS crawl_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                started_at TEXT NOT NULL,
                finished_at TEXT,
                status TEXT NOT NULL DEFAULT 'running',
                week_label TEXT NOT NULL,
                basic_model TEXT,
                editor_model TEXT,
                editor_thinking_level TEXT,
                agent1_count INTEGER DEFAULT 0,
                agent2_count INTEGER DEFAULT 0,
                curated_count INTEGER DEFAULT 0,
                mode TEXT DEFAULT 'heuristic',
                summary TEXT,
                error TEXT
            );

            CREATE TABLE IF NOT EXISTS raw_candidates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id INTEGER NOT NULL,
                agent_name TEXT NOT NULL,
                source_group TEXT NOT NULL,
                source_platform TEXT NOT NULL,
                title TEXT NOT NULL,
                url TEXT NOT NULL,
                description TEXT,
                category TEXT,
                tags_json TEXT DEFAULT '[]',
                metrics_json TEXT DEFAULT '{}',
                tech_score REAL DEFAULT 0,
                convenience_score REAL DEFAULT 0,
                completeness_score REAL DEFAULT 0,
                overall_score REAL DEFAULT 0,
                agent_comment TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(run_id) REFERENCES crawl_runs(id)
            );

            CREATE TABLE IF NOT EXISTS curated_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id INTEGER NOT NULL,
                item_key TEXT NOT NULL,
                title TEXT NOT NULL,
                url TEXT NOT NULL,
                source_group TEXT NOT NULL,
                source_platform TEXT NOT NULL,
                category TEXT NOT NULL,
                description TEXT,
                tags_json TEXT DEFAULT '[]',
                metrics_json TEXT DEFAULT '{}',
                initial_tech REAL DEFAULT 0,
                initial_convenience REAL DEFAULT 0,
                initial_completeness REAL DEFAULT 0,
                tech_score REAL DEFAULT 0,
                convenience_score REAL DEFAULT 0,
                completeness_score REAL DEFAULT 0,
                total_score REAL DEFAULT 0,
                tier TEXT NOT NULL,
                rank_order INTEGER DEFAULT 99,
                editor_summary TEXT,
                editor_strengths TEXT,
                editor_risks TEXT,
                best_for TEXT,
                difficulty TEXT,
                is_bookmarked INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY(run_id) REFERENCES crawl_runs(id)
            );

            CREATE UNIQUE INDEX IF NOT EXISTS idx_curated_run_key
                ON curated_items(run_id, item_key);

            CREATE TABLE IF NOT EXISTS implementation_guides (
                item_key TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                guide_json TEXT NOT NULL,
                generated_by TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS bookmarks (
                item_key TEXT PRIMARY KEY,
                note TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );
            """
        )


def create_run(week_label: str, basic_model: str, editor_model: str, editor_thinking_level: str, mode: str) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO crawl_runs (started_at, status, week_label, basic_model, editor_model, editor_thinking_level, mode)
            VALUES (?, 'running', ?, ?, ?, ?, ?)
            """,
            (now_iso(), week_label, basic_model, editor_model, editor_thinking_level, mode),
        )
        return int(cur.lastrowid)


def finish_run(
    run_id: int,
    status: str,
    agent1_count: int = 0,
    agent2_count: int = 0,
    curated_count: int = 0,
    summary: str = "",
    error: str = "",
) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE crawl_runs
            SET finished_at = ?, status = ?, agent1_count = ?, agent2_count = ?,
                curated_count = ?, summary = ?, error = ?
            WHERE id = ?
            """,
            (now_iso(), status, agent1_count, agent2_count, curated_count, summary, error, run_id),
        )


def save_raw_candidates(run_id: int, candidates: list[dict[str, Any]]) -> None:
    with get_conn() as conn:
        for c in candidates:
            conn.execute(
                """
                INSERT INTO raw_candidates (
                    run_id, agent_name, source_group, source_platform, title, url,
                    description, category, tags_json, metrics_json,
                    tech_score, convenience_score, completeness_score, overall_score,
                    agent_comment, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    c.get("agent_name", ""),
                    c.get("source_group", ""),
                    c.get("source_platform", ""),
                    c.get("title", ""),
                    c.get("url", ""),
                    c.get("description", ""),
                    c.get("category", "AI 에이전트"),
                    json.dumps(c.get("tags", []), ensure_ascii=False),
                    json.dumps(c.get("metrics", {}), ensure_ascii=False),
                    float(c.get("tech_score", 0)),
                    float(c.get("convenience_score", 0)),
                    float(c.get("completeness_score", 0)),
                    float(c.get("overall_score", 0)),
                    c.get("agent_comment", ""),
                    now_iso(),
                ),
            )


def save_curated_items(run_id: int, items: list[dict[str, Any]]) -> None:
    with get_conn() as conn:
        bookmarked_keys = {
            row["item_key"] for row in conn.execute("SELECT item_key FROM bookmarks").fetchall()
        }
        for idx, it in enumerate(items, start=1):
            key = it["item_key"]
            conn.execute(
                """
                INSERT OR REPLACE INTO curated_items (
                    run_id, item_key, title, url, source_group, source_platform,
                    category, description, tags_json, metrics_json,
                    initial_tech, initial_convenience, initial_completeness,
                    tech_score, convenience_score, completeness_score, total_score,
                    tier, rank_order, editor_summary, editor_strengths, editor_risks,
                    best_for, difficulty, is_bookmarked, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    key,
                    it["title"],
                    it["url"],
                    it["source_group"],
                    it["source_platform"],
                    it.get("category", "AI 에이전트"),
                    it.get("description", ""),
                    json.dumps(it.get("tags", []), ensure_ascii=False),
                    json.dumps(it.get("metrics", {}), ensure_ascii=False),
                    float(it.get("initial_tech", it.get("tech_score", 0))),
                    float(it.get("initial_convenience", it.get("convenience_score", 0))),
                    float(it.get("initial_completeness", it.get("completeness_score", 0))),
                    float(it["tech_score"]),
                    float(it["convenience_score"]),
                    float(it["completeness_score"]),
                    float(it["total_score"]),
                    it["tier"],
                    int(it.get("rank_order", idx)),
                    it.get("editor_summary", ""),
                    it.get("editor_strengths", ""),
                    it.get("editor_risks", ""),
                    it.get("best_for", ""),
                    it.get("difficulty", "보통"),
                    1 if key in bookmarked_keys else 0,
                    now_iso(),
                ),
            )


def get_runs(limit: int = 20) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM crawl_runs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


def get_latest_completed_run() -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM crawl_runs WHERE status = 'completed' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None


def get_curated_items(run_id: int | None = None) -> list[dict[str, Any]]:
    with get_conn() as conn:
        if run_id is None:
            latest = get_latest_completed_run()
            if not latest:
                return []
            run_id = latest["id"]
        rows = conn.execute(
            """
            SELECT c.*, CASE WHEN b.item_key IS NOT NULL THEN 1 ELSE 0 END AS bookmarked
            FROM curated_items c
            LEFT JOIN bookmarks b ON c.item_key = b.item_key
            WHERE c.run_id = ?
            ORDER BY c.rank_order ASC, c.total_score DESC
            """,
            (run_id,),
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["tags"] = json.loads(d.pop("tags_json") or "[]")
            d["metrics"] = json.loads(d.pop("metrics_json") or "{}")
            d["is_bookmarked"] = bool(d.pop("bookmarked"))
            result.append(d)
        return result


def get_raw_candidates(run_id: int) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM raw_candidates WHERE run_id = ? ORDER BY overall_score DESC",
            (run_id,),
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["tags"] = json.loads(d.pop("tags_json") or "[]")
            d["metrics"] = json.loads(d.pop("metrics_json") or "{}")
            result.append(d)
        return result


def get_curated_item_by_key(item_key: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT c.*, CASE WHEN b.item_key IS NOT NULL THEN 1 ELSE 0 END AS bookmarked
            FROM curated_items c
            LEFT JOIN bookmarks b ON c.item_key = b.item_key
            WHERE c.item_key = ?
            ORDER BY c.run_id DESC LIMIT 1
            """,
            (item_key,),
        ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["tags"] = json.loads(d.pop("tags_json") or "[]")
        d["metrics"] = json.loads(d.pop("metrics_json") or "{}")
        d["is_bookmarked"] = bool(d.pop("bookmarked"))
        return d


def toggle_bookmark(item_key: str, note: str = "") -> bool:
    with get_conn() as conn:
        existing = conn.execute(
            "SELECT item_key FROM bookmarks WHERE item_key = ?", (item_key,)
        ).fetchone()
        if existing:
            conn.execute("DELETE FROM bookmarks WHERE item_key = ?", (item_key,))
            conn.execute(
                "UPDATE curated_items SET is_bookmarked = 0 WHERE item_key = ?", (item_key,)
            )
            return False
        else:
            conn.execute(
                "INSERT INTO bookmarks (item_key, note, created_at) VALUES (?, ?, ?)",
                (item_key, note, now_iso()),
            )
            conn.execute(
                "UPDATE curated_items SET is_bookmarked = 1 WHERE item_key = ?", (item_key,)
            )
            return True


def get_saved_guide(item_key: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM implementation_guides WHERE item_key = ?", (item_key,)
        ).fetchone()
        if not row:
            return None
        return {
            "item_key": row["item_key"],
            "title": row["title"],
            "guide": json.loads(row["guide_json"]),
            "generated_by": row["generated_by"],
            "updated_at": row["updated_at"],
        }


def save_guide(item_key: str, title: str, guide: dict[str, Any], generated_by: str) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO implementation_guides (item_key, title, guide_json, generated_by, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (item_key, title, json.dumps(guide, ensure_ascii=False), generated_by, now_iso()),
        )
