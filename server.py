from __future__ import annotations

import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from config import SERVER_PORT, STATIC_DIR, TIERS
from db import (
    get_curated_items,
    get_latest_completed_run,
    get_raw_candidates,
    get_runs,
    init_db,
    toggle_bookmark,
)
from guide_generator import generate_implementation_guide
from llm_client import get_model_summary
from pipeline import get_pipeline_status, trigger_pipeline_async


class DashboardHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        # Keep console logs concise
        pass

    def _send_json(self, payload, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_static(self, file_path: Path) -> None:
        if not file_path.exists() or not file_path.is_file():
            self._send_json({"error": "Not found"}, status=404)
            return
        mime, _ = mimetypes.guess_type(str(file_path))
        if not mime:
            mime = "application/octet-stream"
        data = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", f"{mime}; charset=utf-8" if mime.startswith("text/") or "javascript" in mime else mime)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/api/dashboard":
            run_id_param = qs.get("run_id", [None])[0]
            runs = get_runs(limit=20)
            if run_id_param and run_id_param.isdigit():
                selected_run_id = int(run_id_param)
                current_run = next((r for r in runs if r["id"] == selected_run_id), None)
            else:
                current_run = get_latest_completed_run()
                selected_run_id = current_run["id"] if current_run else None

            items = get_curated_items(selected_run_id) if selected_run_id else []
            self._send_json(
                {
                    "current_run": current_run,
                    "runs": runs,
                    "items": items,
                    "tiers": TIERS,
                    "models": get_model_summary(),
                    "pipeline": get_pipeline_status(),
                }
            )
            return

        if path == "/api/pipeline/status":
            self._send_json(get_pipeline_status())
            return

        if path == "/api/raw":
            run_id_param = qs.get("run_id", [None])[0]
            if run_id_param and run_id_param.isdigit():
                rid = int(run_id_param)
            else:
                latest = get_latest_completed_run()
                rid = latest["id"] if latest else None
            self._send_json({"candidates": get_raw_candidates(rid) if rid else []})
            return

        if path.startswith("/api/guide/"):
            item_key = unquote(path[len("/api/guide/") :]).strip()
            force = qs.get("refresh", ["0"])[0] == "1"
            try:
                result = generate_implementation_guide(item_key, force_refresh=force)
                self._send_json(result)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, status=404)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=500)
            return

        # Static assets
        if path == "/" or path == "/index.html":
            self._send_static(STATIC_DIR / "index.html")
            return
        safe_rel = path.lstrip("/").replace("..", "")
        self._send_static(STATIC_DIR / safe_rel)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/pipeline/run":
            result = trigger_pipeline_async()
            self._send_json(result)
            return

        if path.startswith("/api/bookmark/"):
            item_key = unquote(path[len("/api/bookmark/") :]).strip()
            is_saved = toggle_bookmark(item_key)
            self._send_json({"item_key": item_key, "is_bookmarked": is_saved})
            return

        self._send_json({"error": "Not found"}, status=404)


def run_server() -> None:
    init_db()
    server = ThreadingHTTPServer(("127.0.0.1", SERVER_PORT), DashboardHandler)
    print(f"============================================================")
    print(f" AI 대시보드·에이전트 주간 큐레이션 대시보드 실행 중")
    print(f" 주소: http://127.0.0.1:{SERVER_PORT}")
    print(f" 종료: Ctrl+C")
    print(f"============================================================")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n서버를 종료합니다.")
        server.server_close()


if __name__ == "__main__":
    run_server()
