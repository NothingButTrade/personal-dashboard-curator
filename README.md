# 주간 AI 대시보드 · 에이전트 큐레이션 허브

GitHub(1번)와 워크플로우·에이전트 템플릿 갤러리(2번)를 매주 크롤링하여 **기술 · 편의성 · 완성도** 3가지 기준으로 평가하고,
**수석 에디터 에이전트**가 비판적으로 심사·재배치하여 큐레이션해 주는 개인화 대시보드입니다.

## 멀티 에이전트 아키텍처

1. **Agent 1 (`agents/github_agent.py`)** — GitHub Trending(Python/TypeScript), Topics, 키워드 조합 검색, Awesome 리스트 수집 및 초기 평가 (기본 LLM: `gemini-2.5-flash`)
2. **Agent 2 (`agents/template_agent.py`)** — n8n Templates API, Hugging Face Spaces API, Dify/Coze/Langflow, Streamlit Community 수집 및 초기 평가 (기본 LLM: `gemini-2.5-flash`)
3. **Editor Agent (`agents/editor_agent.py`)** — 1·2번 에이전트 후보를 비판적으로 심사, 중복/과대평가 보정, 균형 배치(`S-Pick`, `A-Featured`, `B-Watchlist`, `Hold`), 강점/한계/난이도 작성
   - **모델 선택 (`gemini-helium` vs `gemini-4-neon`, 둘 다 `xhigh` 지원):**
     - `gemini-helium` (기본값): 입력 **\$1.50** / 출력 **\$7.50** per 1M tokens, 캐시 **\$0.075**, **무료 티어 지원**
     - `gemini-4-neon`: 입력 **\$3.00** / 출력 **\$15.00** per 1M tokens, 캐시 **\$0.15**, 유료 티어 전용
     - 비용이 절반이면서 `xhigh` 추론을 지원하는 **`gemini-helium`**을 기본 채택했으며, `.env`에서 `EDITOR_LLM_MODEL=gemini-4-neon`으로 언제든 전환할 수 있습니다.
4. **구현 가이드 & 참고 소스/영상 버튼 (`guide_generator.py`)** — 대시보드 카드의 **"🛠️ 구현 가이드 · 참고 소스/영상"** 버튼 클릭 시 기술 스택, 단계별 구축 로드맵, 프롬프트 예시, 참고 소스(GitHub/n8n/awesome-selfhosted/HF), YouTube 튜토리얼, X 데모(`min_faves` 필터), GeekNews/Show HN/Reddit/Product Hunt 링크를 모달로 제공합니다.

## 빠른 시작

```powershell
# 1. (선택) API 키 설정 — 미설정 시에도 휴리스틱 평가 모드로 즉시 동작
copy .env.example .env
# .env 파일에 GEMINI_API_KEY, (선택) GITHUB_TOKEN 입력

# 2. 수동 1회 크롤링 + 큐레이션 실행
python scheduler.py --run-now

# 3. 대시보드 웹 서버 실행
python server.py
# 브라우저에서 http://127.0.0.1:8765 접속
```

## 주간 자동 실행 등록

```powershell
# Windows 작업 스케줄러 등록 명령 확인
python scheduler.py --print-task

# 또는 백그라운드 데몬으로 주간 자동 실행
python scheduler.py --daemon
```
