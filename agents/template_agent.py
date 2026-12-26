from __future__ import annotations

import hashlib
import math
from typing import Any

import requests

from config import GITHUB_TOKEN, TEMPLATE_SOURCES
from llm_client import call_basic_llm_json, is_llm_configured

HEADERS = {"User-Agent": "PersonalDashboardCuratorAgent/1.0"}
GH_HEADERS = {"User-Agent": "PersonalDashboardCuratorAgent/1.0", "Accept": "application/vnd.github+json"}
if GITHUB_TOKEN:
    GH_HEADERS["Authorization"] = f"Bearer {GITHUB_TOKEN}"


def _make_item_key(url: str) -> str:
    return hashlib.sha1(url.lower().rstrip("/").encode("utf-8")).hexdigest()[:16]


def _classify_category(text: str) -> str:
    blob = text.lower()
    if any(k in blob for k in ["dashboard", "portal", "streamlit", "monitor", "analytics"]):
        return "개인 대시보드·포탈"
    if any(k in blob for k in ["news", "rss", "summary", "digest", "email"]):
        return "정보 수집·요약"
    if any(k in blob for k in ["slack", "notion", "telegram", "workflow", "automation", "n8n"]):
        return "워크플로우 자동화"
    if any(k in blob for k in ["rag", "chatbot", "knowledge", "dify", "langflow", "coze"]):
        return "RAG·지식 포탈"
    return "AI 에이전트"


def _crawl_n8n_templates(max_per_query: int = 2) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    api_url = TEMPLATE_SOURCES["n8n"]["api_url"]
    queries = TEMPLATE_SOURCES["n8n"]["queries"][:3]
    for q in queries:
        try:
            resp = requests.get(
                api_url,
                headers=HEADERS,
                params={"search": q, "rows": max_per_query},
                timeout=15,
            )
            if resp.status_code != 200:
                continue
            data = resp.json()
            for wf in data.get("workflows", [])[:max_per_query]:
                wf_id = wf.get("id")
                name = wf.get("name") or f"n8n Workflow #{wf_id}"
                views = int(wf.get("totalViews") or 0)
                nodes = [n.get("displayName") or n.get("name", "") for n in (wf.get("nodes") or [])[:5]]
                desc = (wf.get("description") or f"n8n 자동화 워크플로우 템플릿 (노드: {', '.join(nodes)})")[:300]
                wf_url = f"https://n8n.io/workflows/{wf_id}/"
                items.append(
                    {
                        "title": name,
                        "url": wf_url,
                        "description": desc,
                        "source_group": "template",
                        "source_platform": "n8n Templates",
                        "tags": ["n8n", "no-code", "workflow"] + [n.lower() for n in nodes[:3] if n],
                        "metrics": {
                            "views": views,
                            "node_count": len(wf.get("nodes") or []),
                        },
                        "category": _classify_category(f"{name} {desc}"),
                    }
                )
        except Exception as exc:
            print(f"[Agent 2] n8n API warning ({q}): {exc}")
    return items


def _crawl_huggingface_spaces(max_per_query: int = 2) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    api_url = TEMPLATE_SOURCES["huggingface"]["api_url"]
    queries = TEMPLATE_SOURCES["huggingface"]["queries"][:2]
    for q in queries:
        try:
            resp = requests.get(
                api_url,
                headers=HEADERS,
                params={"search": q, "sort": "likes", "direction": -1, "limit": max_per_query},
                timeout=15,
            )
            if resp.status_code != 200:
                continue
            for sp in resp.json()[:max_per_query]:
                sp_id = sp.get("id") or ""
                if not sp_id:
                    continue
                likes = int(sp.get("likes") or 0)
                sdk = sp.get("sdk") or "gradio"
                sp_url = f"https://huggingface.co/spaces/{sp_id}"
                items.append(
                    {
                        "title": sp_id,
                        "url": sp_url,
                        "description": f"Hugging Face Spaces 라이브 웹앱 ({sdk} 기반) — 브라우저에서 즉시 테스트 및 코드 확인 가능.",
                        "source_group": "template",
                        "source_platform": "Hugging Face Spaces",
                        "tags": ["huggingface", "space", sdk, "live-demo"],
                        "metrics": {"likes": likes, "sdk": sdk},
                        "category": _classify_category(f"{sp_id} {q}"),
                    }
                )
        except Exception as exc:
            print(f"[Agent 2] Hugging Face API warning ({q}): {exc}")
    return items


def _crawl_dify_langflow_coze() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    presets = [
        {
            "repo": "langgenius/dify",
            "title": "Dify (RAG·멀티 에이전트 템플릿 플랫폼)",
            "desc": "시각적 워크플로우로 RAG 기반 개인 지식 포탈·챗봇·에이전트를 빠르게 구축하고 템플릿을 바로 배포할 수 있는 오픈소스 플랫폼.",
            "tags": ["dify", "rag", "workflow", "multi-agent", "low-code"],
        },
        {
            "repo": "langflow-ai/langflow",
            "title": "Langflow (드래그&드롭 AI 에이전트 빌더)",
            "desc": "파이썬 기반 시각적 에이전트·RAG 파이프라인 빌더. 설치 없이도 템플릿 구조를 한눈에 파악하고 API로 즉시 연결 가능.",
            "tags": ["langflow", "python", "rag", "visual-builder", "agent"],
        },
        {
            "repo": "coze-dev/coze-studio",
            "title": "Coze Studio (노코드 AI 봇·워크플로우)",
            "desc": "플러그인·지식베이스·멀티 에이전트 템플릿을 GUI로 조립해 업무 자동화 봇을 제작하는 스튜디오.",
            "tags": ["coze", "no-code", "bot", "workflow", "template"],
        },
    ]
    for p in presets:
        url = f"https://github.com/{p['repo']}"
        stars = 35000
        try:
            resp = requests.get(f"https://api.github.com/repos/{p['repo']}", headers=GH_HEADERS, timeout=10)
            if resp.status_code == 200:
                data = resp.json()
                stars = int(data.get("stargazers_count") or stars)
        except Exception:
            pass
        items.append(
            {
                "title": p["title"],
                "url": url,
                "description": p["desc"],
                "source_group": "template",
                "source_platform": "Dify / Coze / Langflow",
                "tags": p["tags"],
                "metrics": {"stars": stars},
                "category": "RAG·지식 포탈",
            }
        )
    return items


def _crawl_streamlit_gallery() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    q = TEMPLATE_SOURCES["streamlit"]["github_query"]
    try:
        resp = requests.get(
            "https://api.github.com/search/repositories",
            headers=GH_HEADERS,
            params={"q": q, "sort": "stars", "order": "desc", "per_page": 3},
            timeout=12,
        )
        if resp.status_code == 200:
            for repo in resp.json().get("items", [])[:3]:
                desc = repo.get("description") or "Streamlit 기반 AI API 연동 미니 대시보드 웹앱."
                items.append(
                    {
                        "title": repo.get("full_name", ""),
                        "url": repo.get("html_url", ""),
                        "description": desc,
                        "source_group": "template",
                        "source_platform": "Streamlit Community",
                        "tags": ["streamlit", "python", "dashboard", "mini-app"],
                        "metrics": {"stars": int(repo.get("stargazers_count") or 0)},
                        "category": "개인 대시보드·포탈",
                    }
                )
    except Exception as exc:
        print(f"[Agent 2] Streamlit search warning: {exc}")
    return items


def _heuristic_score_template(item: dict[str, Any]) -> dict[str, Any]:
    m = item.get("metrics", {})
    platform = item.get("source_platform", "")
    views = int(m.get("views", 0))
    likes = int(m.get("likes", 0))
    stars = int(m.get("stars", 0))
    popularity = max(views / 100.0, likes * 2.0, stars / 10.0, 10.0)
    pop_factor = min(2.2, math.log10(popularity + 1) * 0.85)

    # 기술 (Technical Depth)
    tech = 6.2 + pop_factor * 0.7
    if "Dify" in platform or "Langflow" in platform:
        tech += 1.0
    elif "Hugging Face" in platform:
        tech += 0.6
    tech = round(min(9.6, max(5.2, tech)), 1)

    # 편의성 (Templates shine in ease of use!)
    conv = 7.2 + pop_factor * 0.45
    if "n8n" in platform:
        conv += 0.9
    elif "Streamlit" in platform:
        conv += 0.6
    conv = round(min(9.7, max(6.0, conv)), 1)

    # 완성도 (Completeness)
    comp = 6.3 + pop_factor * 0.65
    if m.get("node_count", 0) >= 5:
        comp += 0.5
    if stars >= 10000:
        comp += 0.8
    comp = round(min(9.6, max(5.4, comp)), 1)

    overall = round((tech + conv + comp) / 3.0, 2)
    return {
        "tech_score": tech,
        "convenience_score": conv,
        "completeness_score": comp,
        "overall_score": overall,
        "agent_comment": (
            f"{platform} 기반 즉시 구조 파악 가능. "
            f"노코드/로우코드 관점에서 도입 진입장벽이 낮음."
        ),
    }


def _evaluate_with_basic_llm(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not is_llm_configured() or not items:
        for it in items:
            it.update(_heuristic_score_template(it))
        return items

    payload = [
        {
            "idx": i,
            "title": it["title"],
            "description": it["description"][:280],
            "platform": it["source_platform"],
            "tags": it["tags"],
            "metrics": it["metrics"],
        }
        for i, it in enumerate(items)
    ]
    prompt = f"""
다음은 워크플로우·에이전트 템플릿 갤러리(n8n, Dify/Coze/Langflow, Hugging Face Spaces, Streamlit)에서 수집한 후보 목록입니다.
각 항목을 기술(tech_score), 편의성(convenience_score), 완성도(completeness_score) 3가지 항목(각 0.0~10.0)으로 평가하고,
간단한 한국어 한 줄 코멘트(agent_comment)를 작성해 JSON 배열로 반환하세요.

형식:
[{{"idx": 0, "tech_score": 8.0, "convenience_score": 9.1, "completeness_score": 8.2, "agent_comment": "..."}}]

후보 목록:
{payload}
"""
    res = call_basic_llm_json(
        prompt,
        system_instruction="당신은 노코드/로우코드 워크플로우 및 AI 에이전트 템플릿을 평가하는 리서치 에이전트입니다. 반드시 JSON 배열만 반환하세요.",
    )
    if isinstance(res, list):
        score_map = {int(r["idx"]): r for r in res if isinstance(r, dict) and "idx" in r}
        for i, it in enumerate(items):
            if i in score_map:
                r = score_map[i]
                t = round(float(r.get("tech_score", 7.0)), 1)
                c = round(float(r.get("convenience_score", 7.5)), 1)
                p = round(float(r.get("completeness_score", 7.0)), 1)
                it.update(
                    {
                        "tech_score": t,
                        "convenience_score": c,
                        "completeness_score": p,
                        "overall_score": round((t + c + p) / 3.0, 2),
                        "agent_comment": str(r.get("agent_comment", "")),
                    }
                )
            else:
                it.update(_heuristic_score_template(it))
    else:
        for it in items:
            it.update(_heuristic_score_template(it))
    return items


def run_template_agent(progress_cb=None) -> list[dict[str, Any]]:
    """Agent 2: Crawl & evaluate n8n Templates, Dify/Coze/Langflow, Hugging Face Spaces, Streamlit."""
    collected: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    def add_items(new_items: list[dict[str, Any]]) -> None:
        for it in new_items:
            u = (it.get("url") or "").lower().rstrip("/")
            if not u or u in seen_urls:
                continue
            seen_urls.add(u)
            it["agent_name"] = "Agent 2 (Templates)"
            it["item_key"] = _make_item_key(u)
            collected.append(it)

    if progress_cb:
        progress_cb("Agent 2: n8n 워크플로우 템플릿 수집 중...")
    add_items(_crawl_n8n_templates(max_per_query=2))

    if progress_cb:
        progress_cb("Agent 2: Hugging Face Spaces 수집 중...")
    add_items(_crawl_huggingface_spaces(max_per_query=2))

    if progress_cb:
        progress_cb("Agent 2: Dify / Coze / Langflow 템플릿 플랫폼 확인 중...")
    add_items(_crawl_dify_langflow_coze())

    if progress_cb:
        progress_cb("Agent 2: Streamlit 미니 대시보드 탐색 중...")
    add_items(_crawl_streamlit_gallery())

    if progress_cb:
        progress_cb(f"Agent 2: 수집된 {len(collected)}개 템플릿 후보 평가 중...")
    evaluated = _evaluate_with_basic_llm(collected[:16])
    evaluated.sort(key=lambda x: x.get("overall_score", 0), reverse=True)
    return evaluated
