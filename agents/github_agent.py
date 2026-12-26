from __future__ import annotations

import hashlib
import math
import time
from datetime import datetime, timezone
from typing import Any

import requests
from bs4 import BeautifulSoup

from config import (
    GITHUB_AWESOME_QUERIES,
    GITHUB_KEYWORD_QUERIES,
    GITHUB_TOKEN,
    GITHUB_TOPICS,
    GITHUB_TRENDING_LANGUAGES,
)
from llm_client import call_basic_llm_json, is_llm_configured

HEADERS = {
    "User-Agent": "PersonalDashboardCuratorAgent/1.0",
    "Accept": "application/vnd.github+json",
}
if GITHUB_TOKEN:
    HEADERS["Authorization"] = f"Bearer {GITHUB_TOKEN}"


def _make_item_key(url: str) -> str:
    return hashlib.sha1(url.lower().rstrip("/").encode("utf-8")).hexdigest()[:16]


def _classify_category(text: str, topics: list[str]) -> str:
    blob = (text + " " + " ".join(topics)).lower()
    if any(k in blob for k in ["dashboard", "homepage", "homarr", "glance", "portal", "self-hosted", "selfhosted"]):
        return "개인 대시보드·포탈"
    if any(k in blob for k in ["mcp", "model-context-protocol", "server"]):
        return "MCP 서버·연동"
    if any(k in blob for k in ["news", "rss", "aggregator", "digest", "summary"]):
        return "정보 수집·요약"
    if any(k in blob for k in ["awesome", "curated", "list"]):
        return "큐레이션 모음집"
    if any(k in blob for k in ["n8n", "workflow", "automation", "pipeline"]):
        return "워크플로우 자동화"
    return "AI 에이전트"


def _crawl_github_trending(lang: str, max_items: int = 4) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    url = f"https://github.com/trending/{lang}?since=weekly"
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": HEADERS["User-Agent"]},
            timeout=15,
        )
        if resp.status_code != 200:
            return items
        soup = BeautifulSoup(resp.text, "html.parser")
        for row in soup.select("article.Box-row")[: max_items * 2]:
            link = row.select_one("h2 a")
            if not link:
                continue
            href = (link.get("href") or "").strip()
            repo_name = " ".join(link.get_text(" ", strip=True).split()).replace(" / ", "/")
            desc_el = row.select_one("p")
            desc = desc_el.get_text(" ", strip=True) if desc_el else ""
            blob = f"{repo_name} {desc}".lower()
            # Filter for relevant dashboard / agent / automation / llm / mcp repos
            if not any(
                k in blob
                for k in [
                    "agent", "llm", "ai", "mcp", "dashboard", "workflow",
                    "automation", "self-host", "rag", "assistant", "news",
                    "streamlit", "portal", "bot", "gpt", "claude", "gemini",
                ]
            ):
                continue
            star_text = ""
            for a_tag in row.select("a.Link--muted"):
                if "stargazers" in (a_tag.get("href") or ""):
                    star_text = a_tag.get_text(strip=True).replace(",", "")
                    break
            stars = int(star_text) if star_text.isdigit() else 500
            repo_url = f"https://github.com{href}"
            items.append(
                {
                    "title": repo_name,
                    "url": repo_url,
                    "description": desc,
                    "source_group": "github",
                    "source_platform": f"GitHub Trending ({lang.title()})",
                    "tags": [lang, "trending-weekly"],
                    "metrics": {
                        "stars": stars,
                        "forks": 0,
                        "language": lang.title(),
                        "pushed_at": datetime.now(timezone.utc).isoformat(),
                        "has_license": True,
                    },
                    "category": _classify_category(desc, [lang]),
                }
            )
            if len(items) >= max_items:
                break
    except Exception as exc:
        print(f"[Agent 1] GitHub Trending ({lang}) warning: {exc}")
    return items


def _search_github_repos(query: str, platform_label: str, per_page: int = 3) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    api_url = "https://api.github.com/search/repositories"
    params = {"q": query, "sort": "stars", "order": "desc", "per_page": per_page}
    try:
        resp = requests.get(api_url, headers=HEADERS, params=params, timeout=15)
        if resp.status_code != 200:
            print(f"[Agent 1] GitHub API {resp.status_code} for query={query!r}")
            return items
        data = resp.json()
        for repo in data.get("items", []):
            topics = repo.get("topics") or []
            desc = repo.get("description") or ""
            items.append(
                {
                    "title": repo.get("full_name", ""),
                    "url": repo.get("html_url", ""),
                    "description": desc,
                    "source_group": "github",
                    "source_platform": platform_label,
                    "tags": topics[:6],
                    "metrics": {
                        "stars": int(repo.get("stargazers_count") or 0),
                        "forks": int(repo.get("forks_count") or 0),
                        "open_issues": int(repo.get("open_issues_count") or 0),
                        "language": repo.get("language") or "Multi",
                        "pushed_at": repo.get("pushed_at") or "",
                        "has_license": bool(repo.get("license")),
                    },
                    "category": _classify_category(f"{repo.get('full_name','')} {desc}", topics),
                }
            )
    except Exception as exc:
        print(f"[Agent 1] GitHub search warning ({query}): {exc}")
    return items


def _heuristic_score_github(item: dict[str, Any]) -> dict[str, Any]:
    m = item.get("metrics", {})
    stars = max(1, int(m.get("stars", 1)))
    forks = int(m.get("forks", 0))
    has_license = bool(m.get("has_license", False))
    desc = (item.get("description") or "").lower()
    tags = [t.lower() for t in item.get("tags", [])]

    star_factor = min(10.0, math.log10(stars + 1) * 2.1)
    fork_bonus = min(1.5, math.log10(forks + 1) * 0.45) if forks > 0 else 0.6

    # 기술 (Technical Depth)
    tech = 6.2 + star_factor * 0.25 + fork_bonus * 0.5
    if any(k in desc + " ".join(tags) for k in ["mcp", "agent", "multi-agent", "rag", "typescript", "python", "self-hosted", "docker"]):
        tech += 0.7
    tech = round(min(9.8, max(5.0, tech)), 1)

    # 편의성 (Ease of Use / Convenience)
    conv = 6.0 + (0.6 if has_license else 0.0)
    if any(k in desc + " ".join(tags) for k in ["docker", "dashboard", "one-click", "ui", "streamlit", "no-code", "template", "awesome", "self-hosted", "simple"]):
        conv += 1.4
    if m.get("language", "").lower() in ("python", "typescript", "javascript"):
        conv += 0.4
    conv = round(min(9.6, max(4.8, conv)), 1)

    # 완성도 (Completeness / Maturity)
    comp = 5.8 + star_factor * 0.28 + (0.5 if has_license else 0.0) + fork_bonus * 0.4
    pushed_at = m.get("pushed_at") or ""
    if pushed_at:
        try:
            dt = datetime.fromisoformat(pushed_at.replace("Z", "+00:00"))
            days_ago = (datetime.now(timezone.utc) - dt).days
            if days_ago <= 30:
                comp += 0.8
            elif days_ago <= 90:
                comp += 0.4
            elif days_ago > 365:
                comp -= 0.9
        except Exception:
            pass
    comp = round(min(9.8, max(4.8, comp)), 1)

    overall = round((tech + conv + comp) / 3.0, 2)
    return {
        "tech_score": tech,
        "convenience_score": conv,
        "completeness_score": comp,
        "overall_score": overall,
        "agent_comment": (
            f"Stars {stars:,}개 기반 검증된 오픈소스. "
            f"{'Docker/UI·편의성 요소 강점' if conv >= 7.8 else '개발자 커스터마이징에 적합'}."
        ),
    }


def _evaluate_with_basic_llm(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not is_llm_configured() or not items:
        for it in items:
            it.update(_heuristic_score_github(it))
        return items

    payload = [
        {
            "idx": i,
            "title": it["title"],
            "description": it["description"][:280],
            "platform": it["source_platform"],
            "tags": it["tags"],
            "stars": it["metrics"].get("stars", 0),
            "language": it["metrics"].get("language", ""),
        }
        for i, it in enumerate(items)
    ]
    prompt = f"""
다음은 GitHub에서 수집한 AI 대시보드/에이전트/자동화 후보 목록입니다.
각 항목을 기술(tech_score), 편의성(convenience_score), 완성도(completeness_score) 3가지 항목(각 0.0~10.0)으로 평가하고,
간단한 한국어 한 줄 코멘트(agent_comment)를 작성해 JSON 배열로 반환하세요.

형식:
[{{"idx": 0, "tech_score": 8.5, "convenience_score": 7.8, "completeness_score": 8.2, "agent_comment": "..."}}]

후보 목록:
{payload}
"""
    res = call_basic_llm_json(
        prompt,
        system_instruction="당신은 GitHub 오픈소스 대시보드/에이전트를 객관적으로 평가하는 기술 리서치 에이전트입니다. 반드시 JSON 배열만 반환하세요.",
    )
    if isinstance(res, list):
        score_map = {int(r["idx"]): r for r in res if isinstance(r, dict) and "idx" in r}
        for i, it in enumerate(items):
            if i in score_map:
                r = score_map[i]
                t = round(float(r.get("tech_score", 7.0)), 1)
                c = round(float(r.get("convenience_score", 7.0)), 1)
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
                it.update(_heuristic_score_github(it))
    else:
        for it in items:
            it.update(_heuristic_score_github(it))
    return items


def run_github_agent(progress_cb=None) -> list[dict[str, Any]]:
    """Agent 1: Crawl & evaluate GitHub Trending, Topics, Keyword combos, and Awesome lists."""
    collected: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    def add_items(new_items: list[dict[str, Any]]) -> None:
        for it in new_items:
            u = (it.get("url") or "").lower().rstrip("/")
            if not u or u in seen_urls:
                continue
            seen_urls.add(u)
            it["agent_name"] = "Agent 1 (GitHub)"
            it["item_key"] = _make_item_key(u)
            collected.append(it)

    if progress_cb:
        progress_cb("Agent 1: GitHub Trending (Python / TypeScript) 수집 중...")
    for lang in GITHUB_TRENDING_LANGUAGES:
        add_items(_crawl_github_trending(lang, max_items=3))

    # Topics (pick top 4 to stay fast & friendly to unauthenticated rate limits)
    if progress_cb:
        progress_cb("Agent 1: GitHub Topics 검색 중...")
    for topic in GITHUB_TOPICS[:4]:
        add_items(_search_github_repos(f"topic:{topic}", f"GitHub Topic ({topic})", per_page=2))
        if not GITHUB_TOKEN:
            time.sleep(0.4)

    # Keyword combo search
    if progress_cb:
        progress_cb("Agent 1: GitHub 키워드 조합 검색 중...")
    for kw in GITHUB_KEYWORD_QUERIES[:2]:
        add_items(_search_github_repos(kw, "GitHub Search", per_page=2))
        if not GITHUB_TOKEN:
            time.sleep(0.4)

    # Awesome lists
    if progress_cb:
        progress_cb("Agent 1: GitHub Awesome 리스트 수집 중...")
    for aw in GITHUB_AWESOME_QUERIES[:2]:
        add_items(_search_github_repos(aw, "GitHub Awesome", per_page=1))
        if not GITHUB_TOKEN:
            time.sleep(0.4)

    # Guarantee awesome-selfhosted is always checked if missing
    if not any("awesome-selfhosted" in it["url"].lower() for it in collected):
        add_items(
            [
                {
                    "agent_name": "Agent 1 (GitHub)",
                    "item_key": _make_item_key("https://github.com/awesome-selfhosted/awesome-selfhosted"),
                    "title": "awesome-selfhosted/awesome-selfhosted",
                    "url": "https://github.com/awesome-selfhosted/awesome-selfhosted",
                    "description": "직접 배포 가능한 개인용 대시보드(Homarr, Homepage, Glance), RSS 수집기, 자동화 도구 총정리 저장소.",
                    "source_group": "github",
                    "source_platform": "GitHub Awesome",
                    "tags": ["self-hosted", "dashboard", "awesome", "portal"],
                    "metrics": {
                        "stars": 220000,
                        "forks": 10000,
                        "language": "Markdown",
                        "pushed_at": datetime.now(timezone.utc).isoformat(),
                        "has_license": True,
                    },
                    "category": "개인 대시보드·포탈",
                }
            ]
        )

    # Evaluate candidates with Basic LLM (or heuristic fallback)
    if progress_cb:
        progress_cb(f"Agent 1: 수집된 {len(collected)}개 GitHub 후보 평가 중...")
    evaluated = _evaluate_with_basic_llm(collected[:18])
    evaluated.sort(key=lambda x: x.get("overall_score", 0), reverse=True)
    return evaluated
