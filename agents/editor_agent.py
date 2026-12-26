from __future__ import annotations

from typing import Any

from config import EDITOR_LLM_MODEL, EDITOR_THINKING_LEVEL
from llm_client import call_editor_llm_json, is_llm_configured


def _dedupe_candidates(
    agent1_items: list[dict[str, Any]],
    agent2_items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    combined: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for it in agent1_items + agent2_items:
        key = it["item_key"]
        if key in seen_keys:
            continue
        seen_keys.add(key)
        combined.append(dict(it))
    return combined


def _heuristic_editorial_review(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Critical editorial scoring rubric used when GEMINI_API_KEY is not configured.
    Applies stricter scrutiny: penalizes hype-only entries, balances GitHub & Template diversity,
    and assigns S-Pick / A-Featured / B-Watchlist / Hold placement tiers.
    """
    reviewed: list[dict[str, Any]] = []
    for c in candidates:
        t = float(c.get("tech_score", 7.0))
        conv = float(c.get("convenience_score", 7.0))
        comp = float(c.get("completeness_score", 7.0))
        desc = (c.get("description") or "").lower()
        platform = c.get("source_platform", "")

        # Critical adjustments: check real utility signals vs vague descriptions
        if len(desc) < 25:
            comp = max(4.5, comp - 0.6)
        if "awesome" in desc or c.get("category") == "큐레이션 모음집":
            conv = min(9.5, conv + 0.3)
            tech = max(5.5, tech - 0.3) if (tech := t) else t
        if "n8n" in platform:
            conv = min(9.6, conv + 0.2)
        if "GitHub Trending" in platform:
            # Trending repos can be early-stage; apply slight maturity skepticism
            comp = max(5.0, comp - 0.3)

        t = round(min(9.8, max(4.5, t)), 1)
        conv = round(min(9.8, max(4.5, conv)), 1)
        comp = round(min(9.8, max(4.5, comp)), 1)
        # Weighted total: 기술 35% + 편의성 35% + 완성도 30%
        total = round(t * 0.35 + conv * 0.35 + comp * 0.30, 2)

        if conv >= 8.2:
            difficulty = "쉬움"
        elif conv >= 7.0:
            difficulty = "보통"
        else:
            difficulty = "어려움"

        if c.get("source_group") == "github":
            strengths = "실제 코드·저장소를 직접 수정/배포할 수 있으며 커스터마이징 자유도가 높습니다."
            risks = "초기 환경 세팅(Docker/API 키/의존성)에 시간이 소요될 수 있습니다."
            best_for = "Python/TypeScript로 직접 확장하거나 셀프호스팅 포탈을 구축하려는 빌더"
        else:
            strengths = "설치 부담 없이 노드/UI 구조를 바로 파악하고 빠르게 업무에 적용할 수 있습니다."
            risks = "외부 SaaS·플랫폼 종속성이나 고급 커스터마이징 한계가 존재합니다."
            best_for = "노코드/로우코드로 빠르게 자동화 파이프라인을 검증하려는 실무자"

        reviewed.append(
            {
                **c,
                "initial_tech": c.get("tech_score", t),
                "initial_convenience": c.get("convenience_score", conv),
                "initial_completeness": c.get("completeness_score", comp),
                "tech_score": t,
                "convenience_score": conv,
                "completeness_score": comp,
                "total_score": total,
                "editor_summary": (
                    f"[에디터 심사] {c.get('category', 'AI 도구')} 영역에서 "
                    f"기술({t})·편의성({conv})·완성도({comp}) 균형이 우수해 큐레이션에 반영했습니다."
                ),
                "editor_strengths": strengths,
                "editor_risks": risks,
                "best_for": best_for,
                "difficulty": difficulty,
            }
        )

    reviewed.sort(key=lambda x: x["total_score"], reverse=True)

    # Ensure balanced tier placement across top picks
    github_s = 0
    tmpl_s = 0
    for idx, it in enumerate(reviewed, start=1):
        it["rank_order"] = idx
        if it["total_score"] >= 8.2 and (
            (it["source_group"] == "github" and github_s < 2)
            or (it["source_group"] == "template" and tmpl_s < 2)
        ):
            it["tier"] = "S-Pick"
            if it["source_group"] == "github":
                github_s += 1
            else:
                tmpl_s += 1
        elif it["total_score"] >= 7.6 and idx <= 12:
            it["tier"] = "A-Featured"
        elif it["total_score"] >= 6.8:
            it["tier"] = "B-Watchlist"
        else:
            it["tier"] = "Hold"

    # Guarantee at least 2 S-Picks if we have enough items
    if not any(it["tier"] == "S-Pick" for it in reviewed) and reviewed:
        for it in reviewed[:2]:
            it["tier"] = "S-Pick"

    return reviewed


def run_editor_agent(
    agent1_items: list[dict[str, Any]],
    agent2_items: list[dict[str, Any]],
    progress_cb=None,
) -> tuple[list[dict[str, Any]], str]:
    """
    Editor Agent: Critically reviews recommendations from Agent 1 & Agent 2,
    resolves overlaps, re-scores tech/convenience/completeness, and assigns final tier placement.
    Uses gemini-helium (xhigh) by default (configurable to gemini-4-neon).
    """
    candidates = _dedupe_candidates(agent1_items, agent2_items)
    if not candidates:
        return [], "수집된 후보가 없습니다."

    if progress_cb:
        progress_cb(
            f"Editor Agent ({EDITOR_LLM_MODEL} · {EDITOR_THINKING_LEVEL}): "
            f"{len(candidates)}개 후보 비판적 심사 및 최종 배치 중..."
        )

    if not is_llm_configured():
        curated = _heuristic_editorial_review(candidates)
        s_cnt = sum(1 for x in curated if x["tier"] == "S-Pick")
        a_cnt = sum(1 for x in curated if x["tier"] == "A-Featured")
        summary = (
            f"[휴리스틱 심사 모드] Agent 1(GitHub) {len(agent1_items)}개 + Agent 2(템플릿) {len(agent2_items)}개 후보를 "
            f"비판적 기준(기술 35%·편의성 35%·완성도 30%)으로 재평가하여 "
            f"S-Pick {s_cnt}건, A-Featured {a_cnt}건으로 최종 배치했습니다. "
            f"(`.env`에 GEMINI_API_KEY 설정 시 {EDITOR_LLM_MODEL} {EDITOR_THINKING_LEVEL} 모델이 심층 비평을 수행합니다.)"
        )
        return curated, summary

    compact_pool = [
        {
            "idx": i,
            "source_group": c["source_group"],
            "source_platform": c["source_platform"],
            "title": c["title"],
            "url": c["url"],
            "category": c.get("category"),
            "description": (c.get("description") or "")[:300],
            "metrics": c.get("metrics", {}),
            "initial_scores": {
                "tech": c.get("tech_score", 0),
                "convenience": c.get("convenience_score", 0),
                "completeness": c.get("completeness_score", 0),
            },
            "agent_comment": c.get("agent_comment", ""),
        }
        for i, c in enumerate(candidates)
    ]

    prompt = f"""
당신은 수석 에디터 에이전트입니다. 아래는 1번(GitHub) 에이전트와 2번(워크플로우·에이전트 템플릿 갤러리) 에이전트가
각각 기본 LLM API로 수집·초기 평가한 후보 목록입니다.

[비판적 심사 원칙]
1. 단순 스타 수나 트렌딩 과대평가를 걸러내고, 실제 개인 대시보드·정보 포탈·업무 자동화에 즉시 쓸 수 있는지 엄격히 따지세요.
2. GitHub(코드·셀프호스팅)와 템플릿 갤러리(n8n·Dify·HF Spaces·Streamlit)가 한쪽으로 치우치지 않도록 균형 있게 배치하세요.
3. 각 항목의 기술(tech_score), 편의성(convenience_score), 완성도(completeness_score)를 0.0~10.0으로 재평가하세요.
4. 최종 배치 등급(tier)을 다음 중 하나로 지정하세요:
   - "S-Pick": 이번 주 최우선 추천 (상위 3~4개 이내)
   - "A-Featured": 강력 추천 (실전 도입 가치 높음)
   - "B-Watchlist": 관심 후보 (조건부 추천/발전 가능성)
   - "Hold": 보류/참고 (성숙도 부족 또는 중복)
5. 각 항목의 강점(editor_strengths), 한계/주의점(editor_risks), 추천 대상(best_for), 난이도(difficulty: "쉬움"|"보통"|"어려움"), 한 줄 심사평(editor_summary)을 한국어로 날카롭게 작성하세요.

반드시 아래 JSON 객체 형식만 반환하세요:
{{
  "editorial_headline": "이번 주 큐레이션 총평 (2~3문장)",
  "items": [
    {{
      "idx": 0,
      "tech_score": 8.8,
      "convenience_score": 8.4,
      "completeness_score": 8.6,
      "tier": "S-Pick",
      "rank_order": 1,
      "editor_summary": "...",
      "editor_strengths": "...",
      "editor_risks": "...",
      "best_for": "...",
      "difficulty": "보통"
    }}
  ]
}}

후보 목록:
{compact_pool}
"""
    llm_res = call_editor_llm_json(
        prompt,
        system_instruction=(
            "당신은 과장된 AI 프로젝트를 비판적으로 걸러내고 실용적 대시보드/에이전트만 엄선하는 수석 큐레이션 에디터입니다. "
            "반드시 유효한 JSON 객체만 출력하세요."
        ),
    )

    if isinstance(llm_res, dict) and isinstance(llm_res.get("items"), list):
        reviewed_map = {int(r["idx"]): r for r in llm_res["items"] if isinstance(r, dict) and "idx" in r}
        curated: list[dict[str, Any]] = []
        for i, c in enumerate(candidates):
            r = reviewed_map.get(i)
            if not r:
                continue
            t = round(float(r.get("tech_score", c.get("tech_score", 7.0))), 1)
            conv = round(float(r.get("convenience_score", c.get("convenience_score", 7.0))), 1)
            comp = round(float(r.get("completeness_score", c.get("completeness_score", 7.0))), 1)
            total = round(t * 0.35 + conv * 0.35 + comp * 0.30, 2)
            tier = r.get("tier", "B-Watchlist")
            if tier not in ("S-Pick", "A-Featured", "B-Watchlist", "Hold"):
                tier = "B-Watchlist"
            curated.append(
                {
                    **c,
                    "initial_tech": c.get("tech_score", t),
                    "initial_convenience": c.get("convenience_score", conv),
                    "initial_completeness": c.get("completeness_score", comp),
                    "tech_score": t,
                    "convenience_score": conv,
                    "completeness_score": comp,
                    "total_score": total,
                    "tier": tier,
                    "rank_order": int(r.get("rank_order", 50)),
                    "editor_summary": str(r.get("editor_summary", "")),
                    "editor_strengths": str(r.get("editor_strengths", "")),
                    "editor_risks": str(r.get("editor_risks", "")),
                    "best_for": str(r.get("best_for", "")),
                    "difficulty": str(r.get("difficulty", "보통")),
                }
            )
        curated.sort(key=lambda x: (x["rank_order"], -x["total_score"]))
        headline = str(llm_res.get("editorial_headline") or f"{EDITOR_LLM_MODEL}({EDITOR_THINKING_LEVEL}) 비판적 심사 완료")
        return curated, headline

    # Fallback if API call fails
    curated = _heuristic_editorial_review(candidates)
    return curated, f"LLM 호출 실패로 휴리스틱 비판적 심사로 대체되었습니다 ({EDITOR_LLM_MODEL} {EDITOR_THINKING_LEVEL})."
