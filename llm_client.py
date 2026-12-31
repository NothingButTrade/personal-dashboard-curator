from __future__ import annotations

import json
import re
from typing import Any

import httpx

from config import (
    BASIC_LLM_MODEL,
    BASIC_THINKING_LEVEL,
    EDITOR_LLM_MODEL,
    EDITOR_THINKING_LEVEL,
    GEMINI_API_KEY,
    MODEL_PRICING,
)
from token_tracker import extract_usage_from_rest, record_token_usage


def is_llm_configured() -> bool:
    return bool(GEMINI_API_KEY)


def get_model_summary() -> dict[str, Any]:
    editor_info = MODEL_PRICING.get(EDITOR_LLM_MODEL, {})
    basic_info = MODEL_PRICING.get(BASIC_LLM_MODEL, {})
    return {
        "llm_configured": is_llm_configured(),
        "basic_model": BASIC_LLM_MODEL,
        "basic_thinking_level": BASIC_THINKING_LEVEL,
        "basic_pricing": basic_info,
        "editor_model": EDITOR_LLM_MODEL,
        "editor_thinking_level": EDITOR_THINKING_LEVEL,
        "editor_pricing": editor_info,
        "comparison": {
            "gemini-helium": MODEL_PRICING["gemini-helium"],
            "gemini-4-neon": MODEL_PRICING["gemini-4-neon"],
            "selected_reason": (
                "Gemini Helium(xhigh)은 Gemini 4 Neon(xhigh) 대비 입력·출력 단가가 50% 저렴하며 "
                "(입력 $1.50 vs $3.00 / 출력 $7.50 vs $15.00 per 1M tokens) "
                "무료 티어와 95% 캐시 할인을 지원해 주간 정기 에디터 큐레이션에 가장 비용 효율적입니다."
            ),
        },
    }


def _extract_json(text: str) -> Any:
    """Robustly parse JSON from an LLM response (handles markdown code fences)."""
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence:
        cleaned = fence.group(1).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        # Try finding outermost JSON array or object
        for start_ch, end_ch in (("[", "]"), ("{", "}")):
            s = cleaned.find(start_ch)
            e = cleaned.rfind(end_ch)
            if s != -1 and e != -1 and e > s:
                try:
                    return json.loads(cleaned[s : e + 1])
                except json.JSONDecodeError:
                    continue
        raise


def call_gemini_json(
    prompt: str,
    model: str,
    thinking_level: str = "low",
    system_instruction: str = "",
    timeout: float = 90.0,
) -> Any | None:
    """
    Calls the Gemini Developer API REST endpoint (v1beta generateContent / interactions compatible)
    with optional thinking_level configuration (minimal/low/medium/high/xhigh).
    Returns parsed JSON or None if API key is missing or call fails.
    """
    if not GEMINI_API_KEY:
        return None

    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": GEMINI_API_KEY,
    }

    # Try v1beta Interactions API first for xhigh / modern reasoning models
    if model in ("gemini-helium", "gemini-4-neon", "gemini-4-hydrogen"):
        interactions_url = "https://generativelanguage.googleapis.com/v1beta/interactions"
        full_input = f"{system_instruction}\n\n{prompt}" if system_instruction else prompt
        payload: dict[str, Any] = {
            "model": model,
            "input": full_input,
            "generation_config": {
                "thinking_level": thinking_level,
            },
        }
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.post(interactions_url, headers=headers, json=payload)
                if resp.status_code == 200:
                    data = resp.json()
                    text = data.get("output_text") or ""
                    if not text:
                        outputs = data.get("outputs") or []
                        for out in outputs:
                            if isinstance(out, dict) and out.get("text"):
                                text += out["text"]
                    if text:
                        record_token_usage(
                            project="personal-dashboard-curator",
                            stage=f"interactions_{thinking_level}",
                            model=model,
                            usage=extract_usage_from_rest(data),
                            input_mode="text",
                        )
                        return _extract_json(text)
        except Exception:
            pass  # Fallback to generateContent endpoint below

    # Standard generateContent endpoint (compatible with gemini-2.5-flash and newer)
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body: dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.3,
            "responseMimeType": "application/json",
        },
    }
    if system_instruction:
        body["systemInstruction"] = {"parts": [{"text": system_instruction}]}

    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, headers=headers, json=body)
            resp.raise_for_status()
            data = resp.json()
            record_token_usage(
                project="personal-dashboard-curator",
                stage=f"generateContent_{thinking_level}",
                model=model,
                usage=extract_usage_from_rest(data),
                input_mode="text",
            )
            candidates = data.get("candidates") or []
            if not candidates:
                return None
            parts = candidates[0].get("content", {}).get("parts") or []
            text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
            if not text:
                return None
            return _extract_json(text)
    except Exception as exc:
        print(f"[LLM Warning] {model} call failed: {exc}")
        return None


def call_basic_llm_json(prompt: str, system_instruction: str = "") -> Any | None:
    return call_gemini_json(
        prompt=prompt,
        model=BASIC_LLM_MODEL,
        thinking_level=BASIC_THINKING_LEVEL,
        system_instruction=system_instruction,
        timeout=60.0,
    )


def call_editor_llm_json(prompt: str, system_instruction: str = "") -> Any | None:
    return call_gemini_json(
        prompt=prompt,
        model=EDITOR_LLM_MODEL,
        thinking_level=EDITOR_THINKING_LEVEL,
        system_instruction=system_instruction,
        timeout=120.0,
    )
