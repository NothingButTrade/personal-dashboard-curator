from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "curation.db"
STATIC_DIR = BASE_DIR / "static"

load_dotenv(BASE_DIR / ".env")

# API Keys
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()

# LLM Model Configuration
BASIC_LLM_MODEL = os.getenv("BASIC_LLM_MODEL", "gemini-2.5-flash").strip()
BASIC_THINKING_LEVEL = os.getenv("BASIC_THINKING_LEVEL", "low").strip()

# Editor Agent: gemini-helium (xhigh) vs gemini-4-neon (xhigh)
# Standard pricing (per 1M tokens, Gemini Developer API):
#   gemini-helium : $1.50 input / $7.50 output (free tier available, 95% cache discount)
#   gemini-4-neon : $3.00 input / $15.00 output (paid tier only)
# Default selects gemini-helium for best cost-efficiency with xhigh critical reasoning.
EDITOR_LLM_MODEL = os.getenv("EDITOR_LLM_MODEL", "gemini-helium").strip()
EDITOR_THINKING_LEVEL = os.getenv("EDITOR_THINKING_LEVEL", "medium").strip()

MODEL_PRICING = {
    "gemini-helium": {
        "display_name": "Gemini Helium",
        "input_per_1m": 1.50,
        "output_per_1m": 7.50,
        "cached_per_1m": 0.075,
        "free_tier": True,
        "supports_xhigh": True,
    },
    "gemini-4-neon": {
        "display_name": "Gemini 4 Neon",
        "input_per_1m": 3.00,
        "output_per_1m": 15.00,
        "cached_per_1m": 0.15,
        "free_tier": False,
        "supports_xhigh": True,
    },
    "gemini-2.5-flash": {
        "display_name": "Gemini 2.5 Flash",
        "input_per_1m": 0.30,
        "output_per_1m": 2.50,
        "cached_per_1m": 0.03,
        "free_tier": True,
        "supports_xhigh": False,
    },
}

# Server & Scheduler
SERVER_PORT = int(os.getenv("SERVER_PORT", "8765"))
WEEKLY_DAY = os.getenv("WEEKLY_DAY", "monday").strip().lower()
WEEKLY_TIME = os.getenv("WEEKLY_TIME", "09:00").strip()

# ============================================
# 1. GitHub 수집 대상 설정 (Agent 1)
# ============================================
GITHUB_TOPICS = [
    "ai-agent",
    "llm-agent",
    "workflow-automation",
    "personal-dashboard",
    "self-hosted",
    "mcp",
]

GITHUB_KEYWORD_QUERIES = [
    '"personal dashboard" ai api',
    '"news aggregator" llm',
    '"automation" streamlit',
]

GITHUB_AWESOME_QUERIES = [
    "awesome ai agents",
    "awesome selfhosted",
    "awesome llm apps",
    "awesome n8n",
    "awesome mcp servers",
]

GITHUB_TRENDING_LANGUAGES = ["python", "typescript"]

# ============================================
# 2. 워크플로우·에이전트 템플릿 갤러리 설정 (Agent 2)
# ============================================
TEMPLATE_SOURCES = {
    "n8n": {
        "name": "n8n Templates",
        "url": "https://n8n.io/workflows/",
        "api_url": "https://api.n8n.io/api/templates/search",
        "queries": ["ai agent", "news summary", "email automation", "slack notion"],
    },
    "huggingface": {
        "name": "Hugging Face Spaces",
        "url": "https://huggingface.co/spaces",
        "api_url": "https://huggingface.co/api/spaces",
        "queries": ["ai dashboard", "agent workflow", "news aggregator"],
    },
    "dify_langflow": {
        "name": "Dify / Coze / Langflow",
        "github_repos": [
            "langgenius/dify",
            "langflow-ai/langflow",
            "coze-dev/coze-studio",
        ],
    },
    "streamlit": {
        "name": "Streamlit Community",
        "url": "https://streamlit.io/gallery",
        "github_query": "streamlit dashboard llm OR ai-agent",
    },
}

# ============================================
# 3~5. 구현 가이드/참고 소스·영상 생성 시 참조 허브
# ============================================
DISCOVERY_HUBS = {
    "communities": [
        {"name": "GeekNews (긱뉴스)", "url": "https://news.hada.io/search?q={q}"},
        {"name": "Hacker News (Show HN)", "url": "https://hn.algolia.com/?q=Show+HN+{q}"},
        {"name": "Reddit r/selfhosted", "url": "https://www.reddit.com/r/selfhosted/search/?q={q}&sort=top"},
        {"name": "Reddit r/AI_Agents", "url": "https://www.reddit.com/r/AI_Agents/search/?q={q}&sort=top"},
        {"name": "Reddit r/n8n", "url": "https://www.reddit.com/r/n8n/search/?q={q}&sort=top"},
        {"name": "Product Hunt", "url": "https://www.producthunt.com/search?q={q}"},
    ],
    "x_queries": [
        '"built a dashboard" AI',
        '"personal dashboard" LLM',
        '"automated my" AI agent',
        'open source "ai agent" github',
        '자동화 에이전트 MCP',
    ],
    "youtube_queries": [
        "AI agent workflow tutorial",
        "personal AI dashboard",
        "n8n AI agent",
        "MCP server tutorial",
        "self hosted dashboard",
        "AI 업무 자동화 대시보드",
    ],
}

# Placement tiers decided by Editor Agent
TIERS = [
    {"id": "S-Pick", "label": "S-Pick · 이번 주 필수", "order": 1},
    {"id": "A-Featured", "label": "A-Featured · 강력 추천", "order": 2},
    {"id": "B-Watchlist", "label": "B-Watchlist · 관심 후보", "order": 3},
    {"id": "Hold", "label": "Hold · 보류/참고", "order": 4},
]
