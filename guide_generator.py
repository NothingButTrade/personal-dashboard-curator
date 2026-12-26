from __future__ import annotations

from typing import Any
from urllib.parse import quote_plus

from config import BASIC_LLM_MODEL, BASIC_THINKING_LEVEL, DISCOVERY_HUBS
from db import get_curated_item_by_key, get_saved_guide, save_guide
from llm_client import call_basic_llm_json, is_llm_configured


def _build_search_links(item: dict[str, Any]) -> dict[str, list[dict[str, str]]]:
    title = item.get("title", "")
    # Clean short keyword (e.g. repo name without owner)
    short_name = title.split("/")[-1].split("(")[0].strip()
    category = item.get("category", "AI agent")
    q_short = quote_plus(short_name)
    q_cat = quote_plus(f"{short_name} {category}")

    youtube_links = [
        {
            "label": f"YouTube: {short_name} 튜토리얼",
            "url": f"https://www.youtube.com/results?search_query={quote_plus(short_name + ' tutorial')}",
        },
        {
            "label": f"YouTube: {short_name} 아키텍처·설치 가이드",
            "url": f"https://www.youtube.com/results?search_query={quote_plus(short_name + ' setup architecture')}",
        },
        {
            "label": "YouTube: 나만의 AI 대시보드·업무 자동화",
            "url": f"https://www.youtube.com/results?search_query={quote_plus('personal AI dashboard n8n agent tutorial')}",
        },
        {
            "label": "YouTube: MCP 서버 연동 실전 예제",
            "url": f"https://www.youtube.com/results?search_query={quote_plus('MCP server tutorial AI agent')}",
        },
    ]

    x_dashboard_query = quote_plus('"personal dashboard" LLM min_faves:100')
    x_links = [
        {
            "label": f"X 데모: {short_name} (인기글 필터)",
            "url": f"https://x.com/search?q={quote_plus(short_name + ' min_faves:50')}&src=typed_query&f=top",
        },
        {
            "label": 'X: "personal dashboard" LLM 데모',
            "url": f"https://x.com/search?q={x_dashboard_query}&src=typed_query&f=top",
        },
        {
            "label": "X: 한국어 자동화 에이전트·바이브코딩",
            "url": f"https://x.com/search?q={quote_plus('자동화 에이전트 MCP')}&src=typed_query&f=top",
        },
    ]

    community_links = [
        {"label": hub["name"], "url": hub["url"].format(q=q_short)}
        for hub in DISCOVERY_HUBS["communities"]
    ]

    source_links = [
        {"label": f"원본 페이지 ({item.get('source_platform', 'Source')})", "url": item.get("url", "#")},
        {
            "label": f"GitHub 유사 구현 검색 ({short_name})",
            "url": f"https://github.com/search?q={q_short}&type=repositories",
        },
        {
            "label": f"n8n 유사 워크플로우 검색",
            "url": f"https://n8n.io/workflows/?search={q_short}",
        },
        {
            "label": "awesome-selfhosted (대시보드/자동화 모음)",
            "url": "https://github.com/awesome-selfhosted/awesome-selfhosted",
        },
        {
            "label": "Hugging Face Spaces 유사 데모",
            "url": f"https://huggingface.co/spaces?search={q_short}",
        },
    ]

    return {
        "sources": source_links,
        "youtube": youtube_links,
        "x_demos": x_links,
        "communities": community_links,
    }


def _heuristic_guide(item: dict[str, Any]) -> dict[str, Any]:
    is_github = item.get("source_group") == "github"
    category = item.get("category", "AI 에이전트")
    title = item.get("title", "")
    lang = (item.get("metrics") or {}).get("language", "Python")

    if is_github:
        tech_stack = [
            f"{lang} / REST·MCP API",
            "Docker & Docker Compose (셀프호스팅 배포)",
            "Gemini API (gemini-2.5-flash / gemini-helium)",
            "SQLite 또는 PostgreSQL (이력·상태 저장)",
            "FastAPI 또는 Next.js/Streamlit (대시보드 UI)",
        ]
        steps = [
            f"1단계 · 저장소 구조 파악: '{title}' README와 docker-compose.yml / .env.example을 먼저 확인합니다.",
            "2단계 · 로컬 샌드박스 실행: Docker 또는 가상환경에서 샘플 데이터로 기본 UI와 API 연결을 검증합니다.",
            "3단계 · 개인화 소스 연결: 자주 보는 RSS/GitHub/이메일/노션/슬랙 웹훅을 입력 소스로 붙입니다.",
            "4단계 · 주간 스케줄링 자동화: Cron 또는 Windows 작업 스케줄러로 주기적 수집·요약을 자동 실행합니다.",
        ]
    else:
        tech_stack = [
            f"{item.get('source_platform', '노코드 워크플로우')} 템플릿",
            "Webhook / Cron Trigger (정기 자동화)",
            "LLM 노드 (Gemini API / OpenAI API)",
            "Notion · Slack · Telegram 알림 연동",
            "선택 확장: FastAPI / Streamlit 커스텀 뷰어",
        ]
        steps = [
            f"1단계 · 템플릿 구조 복제: '{title}' 페이지를 열어 입력 트리거 → AI 처리 → 출력 노드 구성을 파악합니다.",
            "2단계 · 인증 키 연결: LLM API 키와 알림 채널(슬랙/텔레그램/노션 등) Credentials만 교체합니다.",
            "3단계 · 소규모 파일럿 테스트: 5~10건의 실제 데이터로 프롬프트 품질과 예외 처리를 검증합니다.",
            "4단계 · 고도화·이식: 안정화되면 Docker 셀프호스팅 또는 Python 마이크로서비스로 확장해 비용을 절감합니다.",
        ]

    return {
        "overview": (
            f"'{title}' ({category})를 내 업무 환경에 맞게 구축·응용하기 위한 기술 스택, "
            f"단계별 실행 로드맵, 참고 소스 및 영상/커뮤니티 링크 모음입니다."
        ),
        "tech_stack": tech_stack,
        "implementation_steps": steps,
        "starter_prompts": [
            f"'{title}'와 유사한 기능을 Python FastAPI + SQLite + Gemini API로 최소 기능 제품(MVP) 형태로 설계해줘.",
            f"이 도구를 주 1회 자동 실행해 결과를 요약하고 대시보드 JSON으로 저장하는 아키텍처를 그려줘.",
        ],
        "links": _build_search_links(item),
    }


def generate_implementation_guide(
    item_key: str,
    force_refresh: bool = False,
    use_llm: bool = True,
) -> dict[str, Any]:
    item = get_curated_item_by_key(item_key)
    if not item:
        raise ValueError(f"항목을 찾을 수 없습니다: {item_key}")

    if not force_refresh:
        cached = get_saved_guide(item_key)
        if cached:
            return cached

    base_links = _build_search_links(item)

    if use_llm and is_llm_configured():
        prompt = f"""
사용자가 아래 큐레이션 항목을 직접 구현하거나 응용하려고 합니다.
관련 기술 스택, 단계별 구축 방법, 바로 써볼 수 있는 아키텍처/코딩 프롬프트 팁을 한국어로 정리해 JSON 객체로 반환하세요.

항목 정보:
- 이름: {item['title']}
- URL: {item['url']}
- 플랫폼: {item['source_platform']} ({item['source_group']})
- 카테고리: {item['category']}
- 설명: {item.get('description', '')}
- 에디터 심사평: {item.get('editor_summary', '')}
- 난이도: {item.get('difficulty', '보통')}

반환 JSON 형식:
{{
  "overview": "이 항목을 내 환경에 구현하는 핵심 전략 (2~3문장)",
  "tech_stack": ["기술1", "기술2", "기술3", "기술4", "기술5"],
  "implementation_steps": ["1단계 · ...", "2단계 · ...", "3단계 · ...", "4단계 · ..."],
  "starter_prompts": ["AI 코딩 도구에 바로 붙여넣을 프롬프트 1", "프롬프트 2"]
}}
"""
        llm_guide = call_basic_llm_json(
            prompt,
            system_instruction="당신은 실전 풀스택·AI 자동화 아키텍트입니다. 반드시 유효한 JSON 객체만 반환하세요.",
        )
        if isinstance(llm_guide, dict) and llm_guide.get("tech_stack"):
            guide = {
                "overview": str(llm_guide.get("overview", "")),
                "tech_stack": list(llm_guide.get("tech_stack", []))[:8],
                "implementation_steps": list(llm_guide.get("implementation_steps", []))[:6],
                "starter_prompts": list(llm_guide.get("starter_prompts", []))[:3],
                "links": base_links,
            }
            generated_by = f"{BASIC_LLM_MODEL} ({BASIC_THINKING_LEVEL})"
            save_guide(item_key, item["title"], guide, generated_by)
            return {
                "item_key": item_key,
                "title": item["title"],
                "guide": guide,
                "generated_by": generated_by,
            }

    guide = _heuristic_guide(item)
    generated_by = "규칙 기반 자동 가이드 (GEMINI_API_KEY 설정 시 LLM 맞춤 생성)"
    save_guide(item_key, item["title"], guide, generated_by)
    return {
        "item_key": item_key,
        "title": item["title"],
        "guide": guide,
        "generated_by": generated_by,
    }
