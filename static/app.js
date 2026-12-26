const state = {
  data: null,
  rawCandidates: [],
  activeView: "curated",
  selectedRunId: null,
  activeGuideKey: null,
  pollTimer: null,
};

function esc(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function fmtMetric(metrics) {
  if (!metrics) return "";
  const parts = [];
  if (metrics.stars) parts.push(`★ ${Number(metrics.stars).toLocaleString()}`);
  if (metrics.views) parts.push(`👁 ${Number(metrics.views).toLocaleString()}`);
  if (metrics.likes) parts.push(`♥ ${Number(metrics.likes).toLocaleString()}`);
  if (metrics.language) parts.push(metrics.language);
  if (metrics.sdk) parts.push(metrics.sdk);
  return parts.join(" · ");
}

function deltaBadge(finalVal, initVal) {
  const diff = Number((Number(finalVal) - Number(initVal)).toFixed(1));
  if (diff > 0) return `<span class="delta-up">▲${diff}</span>`;
  if (diff < 0) return `<span class="delta-down">▼${Math.abs(diff)}</span>`;
  return "";
}

async function fetchDashboard(runId = null) {
  const url = runId ? `/api/dashboard?run_id=${runId}` : "/api/dashboard";
  const res = await fetch(url);
  state.data = await res.json();
  state.selectedRunId = state.data.current_run ? state.data.current_run.id : null;
  renderHeader();
  renderCurrentView();
  if (state.data.pipeline?.running) {
    startPolling();
  }
}

async function fetchRawCandidates() {
  if (!state.selectedRunId) {
    state.rawCandidates = [];
    return;
  }
  const res = await fetch(`/api/raw?run_id=${state.selectedRunId}`);
  const data = await res.json();
  state.rawCandidates = data.candidates || [];
}

function renderHeader() {
  const { current_run, runs, items, models } = state.data;

  // Run dropdown
  const runSelect = document.getElementById("runSelect");
  if (runs.length === 0) {
    runSelect.innerHTML = `<option value="">실행 이력 없음</option>`;
  } else {
    runSelect.innerHTML = runs
      .filter((r) => r.status === "completed")
      .map(
        (r) =>
          `<option value="${r.id}" ${r.id === state.selectedRunId ? "selected" : ""}>${esc(
            r.week_label
          )} (#${r.id} · ${r.curated_count}건)</option>`
      )
      .join("");
  }

  document.getElementById("weekBadge").textContent = current_run
    ? `${current_run.week_label} · ${current_run.mode === "llm" ? "LLM 심사" : "휴리스틱 심사"}`
    : "미실행";

  document.getElementById("editorialHeadline").textContent =
    current_run?.summary ||
    '아직 크롤링 결과가 없습니다. 우측 상단 "지금 크롤링 실행" 버튼을 눌러 Agent 1·2 수집과 Editor 최종 큐레이션을 시작하세요.';

  const modelChips = document.getElementById("modelChips");
  modelChips.innerHTML = `
    <span class="chip">Agent 1·2: ${esc(models.basic_model)} (${esc(models.basic_thinking_level)})</span>
    <span class="chip">Editor: ${esc(models.editor_model)} (${esc(models.editor_thinking_level)})</span>
    <span class="chip">${models.llm_configured ? "● Gemini API 연결됨" : "○ API 키 미설정 (휴리스틱 동작 중)"}</span>
  `;

  document.getElementById("kpiAgent1").textContent = current_run?.agent1_count ?? 0;
  document.getElementById("kpiAgent2").textContent = current_run?.agent2_count ?? 0;
  document.getElementById("kpiSPick").textContent = (items || []).filter((i) => i.tier === "S-Pick").length;
  document.getElementById("kpiBookmarks").textContent = (items || []).filter((i) => i.is_bookmarked).length;
}

function getFilteredItems() {
  const items = state.data?.items || [];
  const tier = document.getElementById("tierFilter").value;
  const source = document.getElementById("sourceFilter").value;
  const sort = document.getElementById("sortSelect").value;
  const q = document.getElementById("searchInput").value.trim().toLowerCase();

  let list = items.filter((it) => {
    if (tier === "BOOKMARKED" && !it.is_bookmarked) return false;
    if (tier !== "ALL" && tier !== "BOOKMARKED" && it.tier !== tier) return false;
    if (source !== "ALL" && it.source_group !== source) return false;
    if (q) {
      const blob = `${it.title} ${it.description} ${it.category} ${(it.tags || []).join(" ")} ${it.source_platform}`.toLowerCase();
      if (!blob.includes(q)) return false;
    }
    return true;
  });

  if (sort === "total") list.sort((a, b) => b.total_score - a.total_score);
  else if (sort === "tech") list.sort((a, b) => b.tech_score - a.tech_score);
  else if (sort === "convenience") list.sort((a, b) => b.convenience_score - a.convenience_score);
  else if (sort === "completeness") list.sort((a, b) => b.completeness_score - a.completeness_score);
  else list.sort((a, b) => a.rank_order - b.rank_order);

  return list;
}

function renderCuratedCards() {
  const container = document.getElementById("itemsContainer");
  const list = getFilteredItems();

  if (list.length === 0) {
    container.innerHTML = `<div class="empty-state">조건에 맞는 큐레이션 항목이 없습니다. 필터를 변경하거나 크롤링을 실행해 보세요.</div>`;
    return;
  }

  container.innerHTML = list
    .map((it) => {
      const sourceLabel = it.source_group === "github" ? "1. GitHub" : "2. 템플릿";
      return `
      <article class="item-card tier-${esc(it.tier)} ${it.is_bookmarked ? "bookmarked" : ""}">
        <div class="card-top">
          <div class="badges-group">
            <span class="badge badge-${esc(it.tier)}">#${it.rank_order} · ${esc(it.tier)}</span>
            <span class="badge badge-${esc(it.source_group)}">${esc(sourceLabel)}</span>
            <span class="badge badge-neutral">${esc(it.category)}</span>
          </div>
          <button class="bookmark-btn ${it.is_bookmarked ? "active" : ""}"
                  data-bookmark="${esc(it.item_key)}"
                  title="선택 / 북마크 저장">
            ${it.is_bookmarked ? "★" : "☆"}
          </button>
        </div>

        <div>
          <h3 class="item-title"><a href="${esc(it.url)}" target="_blank" rel="noopener">${esc(it.title)}</a></h3>
          <p class="item-desc">${esc(it.description || "설명 없음")}</p>
        </div>

        <div class="scores-box">
          <div class="score-row">
            <span class="score-label">기술</span>
            <div class="bar-track"><div class="bar-fill bar-tech" style="width:${it.tech_score * 10}%"></div></div>
            <span class="score-val">${it.tech_score.toFixed(1)}${deltaBadge(it.tech_score, it.initial_tech)}</span>
          </div>
          <div class="score-row">
            <span class="score-label">편의성</span>
            <div class="bar-track"><div class="bar-fill bar-conv" style="width:${it.convenience_score * 10}%"></div></div>
            <span class="score-val">${it.convenience_score.toFixed(1)}${deltaBadge(it.convenience_score, it.initial_convenience)}</span>
          </div>
          <div class="score-row">
            <span class="score-label">완성도</span>
            <div class="bar-track"><div class="bar-fill bar-comp" style="width:${it.completeness_score * 10}%"></div></div>
            <span class="score-val">${it.completeness_score.toFixed(1)}${deltaBadge(it.completeness_score, it.initial_completeness)}</span>
          </div>
          <div class="total-row">
            <span>${esc(it.source_platform)} · ${esc(fmtMetric(it.metrics))}</span>
            <span class="total-score">종합 ${it.total_score.toFixed(2)}</span>
          </div>
        </div>

        <div class="editor-note">
          <div>${esc(it.editor_summary)}</div>
          <details>
            <summary>비판적 심사 상세 보기 (난이도: ${esc(it.difficulty)})</summary>
            <div class="editor-detail-grid">
              <div><strong>강점:</strong> ${esc(it.editor_strengths)}</div>
              <div><strong>한계/주의:</strong> ${esc(it.editor_risks)}</div>
              <div><strong>추천 대상:</strong> ${esc(it.best_for)}</div>
            </div>
          </details>
        </div>

        <div class="card-actions">
          <a class="btn btn-ghost btn-sm" href="${esc(it.url)}" target="_blank" rel="noopener">원본 ↗</a>
          <button class="btn btn-accent btn-sm btn-guide" data-guide="${esc(it.item_key)}">
            🛠️ 구현 가이드 · 참고 소스/영상
          </button>
        </div>
      </article>`;
    })
    .join("");
}

function renderRawTable() {
  const wrap = document.getElementById("rawContainer");
  const source = document.getElementById("sourceFilter").value;
  const q = document.getElementById("searchInput").value.trim().toLowerCase();

  const list = state.rawCandidates.filter((c) => {
    if (source !== "ALL" && c.source_group !== source) return false;
    if (q && !`${c.title} ${c.description} ${c.source_platform}`.toLowerCase().includes(q)) return false;
    return true;
  });

  if (list.length === 0) {
    wrap.innerHTML = `<div class="empty-state">원본 평가 후보 데이터가 없습니다.</div>`;
    return;
  }

  wrap.innerHTML = `
    <table>
      <thead>
        <tr>
          <th>에이전트</th>
          <th>플랫폼</th>
          <th>항목명</th>
          <th>기술</th>
          <th>편의성</th>
          <th>완성도</th>
          <th>평균</th>
          <th>초기 에이전트 코멘트</th>
        </tr>
      </thead>
      <tbody>
        ${list
          .map(
            (c) => `
          <tr>
            <td><span class="badge badge-${esc(c.source_group)}">${esc(c.agent_name)}</span></td>
            <td>${esc(c.source_platform)}</td>
            <td><a href="${esc(c.url)}" target="_blank" rel="noopener">${esc(c.title)}</a></td>
            <td>${Number(c.tech_score).toFixed(1)}</td>
            <td>${Number(c.convenience_score).toFixed(1)}</td>
            <td>${Number(c.completeness_score).toFixed(1)}</td>
            <td><strong>${Number(c.overall_score).toFixed(2)}</strong></td>
            <td class="muted">${esc(c.agent_comment)}</td>
          </tr>`
          )
          .join("")}
      </tbody>
    </table>`;
}

function renderCurrentView() {
  const curatedEl = document.getElementById("itemsContainer");
  const rawEl = document.getElementById("rawContainer");
  if (state.activeView === "curated") {
    curatedEl.classList.remove("hidden");
    rawEl.classList.add("hidden");
    renderCuratedCards();
  } else {
    curatedEl.classList.add("hidden");
    rawEl.classList.remove("hidden");
    renderRawTable();
  }
}

async function openGuideModal(itemKey, refresh = false) {
  state.activeGuideKey = itemKey;
  const modal = document.getElementById("guideModal");
  const body = document.getElementById("guideBody");
  modal.classList.remove("hidden");
  body.innerHTML = `<p class="muted">구현 기술·참고 소스·영상 링크를 생성하는 중입니다...</p>`;

  const res = await fetch(`/api/guide/${encodeURIComponent(itemKey)}${refresh ? "?refresh=1" : ""}`);
  const data = await res.json();
  if (data.error) {
    body.innerHTML = `<p style="color:#fda4af">오류: ${esc(data.error)}</p>`;
    return;
  }

  document.getElementById("guideTitle").textContent = data.title;
  document.getElementById("guideMeta").textContent = `생성 엔진: ${data.generated_by}`;

  const g = data.guide;
  const links = g.links || {};
  body.innerHTML = `
    <div class="guide-section">
      <p style="margin:0;color:#e2e8f0;font-size:13.5px">${esc(g.overview)}</p>
    </div>

    <div class="guide-section">
      <h3>🧩 관련 핵심 기술 스택</h3>
      <div class="chip-row">
        ${(g.tech_stack || []).map((t) => `<span class="chip" style="font-size:12px;padding:5px 10px">${esc(t)}</span>`).join("")}
      </div>
    </div>

    <div class="guide-section">
      <h3>🛠️ 단계별 구현 로드맵</h3>
      <ol class="step-list">
        ${(g.implementation_steps || []).map((s) => `<li>${esc(s)}</li>`).join("")}
      </ol>
    </div>

    <div class="guide-section">
      <h3>📦 참고 소스 · 저장소 · 템플릿</h3>
      <div class="link-grid">
        ${(links.sources || []).map((l) => `<a class="link-card" href="${esc(l.url)}" target="_blank" rel="noopener"><span>${esc(l.label)}</span><span>↗</span></a>`).join("")}
      </div>
    </div>

    <div class="guide-section">
      <h3>🎬 YouTube 구현 튜토리얼 · 아키텍처 영상</h3>
      <div class="link-grid">
        ${(links.youtube || []).map((l) => `<a class="link-card" href="${esc(l.url)}" target="_blank" rel="noopener"><span>${esc(l.label)}</span><span>↗</span></a>`).join("")}
      </div>
    </div>

    <div class="guide-section">
      <h3>𝕏 최신 데모 &amp; 3번 큐레이션 커뮤니티 검증</h3>
      <div class="link-grid">
        ${[...(links.x_demos || []), ...(links.communities || [])]
          .map((l) => `<a class="link-card" href="${esc(l.url)}" target="_blank" rel="noopener"><span>${esc(l.label)}</span><span>↗</span></a>`)
          .join("")}
      </div>
    </div>

    <div class="guide-section">
      <h3>💬 바로 써볼 구현용 프롬프트 예시</h3>
      ${(g.starter_prompts || [])
        .map(
          (p) => `
        <div class="prompt-box" style="margin-bottom:8px">
          <span>${esc(p)}</span>
          <button class="btn btn-ghost btn-sm" data-copy="${esc(p)}">복사</button>
        </div>`
        )
        .join("")}
    </div>
  `;
}

function openModelModal() {
  const m = state.data?.models;
  if (!m) return;
  const h = m.comparison["gemini-helium"];
  const n = m.comparison["gemini-4-neon"];
  document.getElementById("modelModalBody").innerHTML = `
    <p class="muted">${esc(m.comparison.selected_reason)}</p>
    <table class="model-table">
      <thead>
        <tr>
          <th>모델</th>
          <th>입력 (/1M)</th>
          <th>출력 (/1M)</th>
          <th>캐시 읽기</th>
          <th>무료 티어</th>
          <th>xhigh</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td><strong>Gemini Helium</strong> (기본 채택)</td>
          <td>$${h.input_per_1m.toFixed(2)}</td>
          <td>$${h.output_per_1m.toFixed(2)}</td>
          <td>$${h.cached_per_1m.toFixed(3)}</td>
          <td>지원</td>
          <td>지원</td>
        </tr>
        <tr>
          <td>Gemini 4 Neon</td>
          <td>$${n.input_per_1m.toFixed(2)}</td>
          <td>$${n.output_per_1m.toFixed(2)}</td>
          <td>$${n.cached_per_1m.toFixed(3)}</td>
          <td>유료 전용</td>
          <td>지원</td>
        </tr>
      </tbody>
    </table>
    <div class="guide-section">
      <h3>현재 적용된 설정 (.env)</h3>
      <ul class="step-list">
        <li><strong>Agent 1·2 (수집/초기 평가):</strong> <code>${esc(m.basic_model)}</code> (thinking: <code>${esc(m.basic_thinking_level)}</code>)</li>
        <li><strong>Editor Agent (비판적 심사):</strong> <code>${esc(m.editor_model)}</code> (thinking: <code>${esc(m.editor_thinking_level)}</code>)</li>
        <li><strong>전환 방법:</strong> <code>.env</code>에서 <code>EDITOR_LLM_MODEL=gemini-4-neon</code>으로 바꾸면 즉시 전환됩니다.</li>
      </ul>
    </div>
  `;
  document.getElementById("modelModal").classList.remove("hidden");
}

function startPolling() {
  const banner = document.getElementById("statusBanner");
  const msg = document.getElementById("statusMessage");
  const btn = document.getElementById("runCrawlBtn");
  banner.classList.remove("hidden");
  btn.disabled = true;

  if (state.pollTimer) clearInterval(state.pollTimer);
  state.pollTimer = setInterval(async () => {
    const res = await fetch("/api/pipeline/status");
    const st = await res.json();
    msg.textContent = st.message;
    if (!st.running) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
      btn.disabled = false;
      await fetchDashboard();
      if (state.activeView === "raw") await fetchRawCandidates();
      setTimeout(() => banner.classList.add("hidden"), 4500);
    }
  }, 1500);
}

// Event bindings
document.addEventListener("click", async (e) => {
  const closeId = e.target.closest("[data-close]")?.dataset.close;
  if (closeId) {
    document.getElementById(closeId).classList.add("hidden");
    return;
  }

  const guideBtn = e.target.closest("[data-guide]");
  if (guideBtn) {
    await openGuideModal(guideBtn.dataset.guide, false);
    return;
  }

  const bmBtn = e.target.closest("[data-bookmark]");
  if (bmBtn) {
    const key = bmBtn.dataset.bookmark;
    const res = await fetch(`/api/bookmark/${encodeURIComponent(key)}`, { method: "POST" });
    const data = await res.json();
    const target = state.data.items.find((i) => i.item_key === key);
    if (target) target.is_bookmarked = data.is_bookmarked;
    renderHeader();
    renderCuratedCards();
    return;
  }

  const copyBtn = e.target.closest("[data-copy]");
  if (copyBtn) {
    navigator.clipboard.writeText(copyBtn.dataset.copy);
    const old = copyBtn.textContent;
    copyBtn.textContent = "복사됨!";
    setTimeout(() => (copyBtn.textContent = old), 1200);
    return;
  }

  const tabBtn = e.target.closest(".tab-btn");
  if (tabBtn) {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    tabBtn.classList.add("active");
    state.activeView = tabBtn.dataset.view;
    if (state.activeView === "raw") await fetchRawCandidates();
    renderCurrentView();
  }
});

document.getElementById("runCrawlBtn").addEventListener("click", async () => {
  const res = await fetch("/api/pipeline/run", { method: "POST" });
  const data = await res.json();
  document.getElementById("statusMessage").textContent = data.message;
  startPolling();
});

document.getElementById("modelInfoBtn").addEventListener("click", openModelModal);
document.getElementById("guideRefreshBtn").addEventListener("click", () => {
  if (state.activeGuideKey) openGuideModal(state.activeGuideKey, true);
});

document.getElementById("runSelect").addEventListener("change", async (e) => {
  if (e.target.value) {
    await fetchDashboard(Number(e.target.value));
    if (state.activeView === "raw") await fetchRawCandidates();
  }
});

["tierFilter", "sourceFilter", "sortSelect"].forEach((id) =>
  document.getElementById(id).addEventListener("change", renderCurrentView)
);
document.getElementById("searchInput").addEventListener("input", renderCurrentView);

// Initial load
fetchDashboard();
