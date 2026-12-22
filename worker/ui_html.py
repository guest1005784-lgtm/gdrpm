UI_HTML = r"""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <meta name="theme-color" content="#09090b" />
  <title>GDR 워커 설정</title>
  <link rel="stylesheet" as="style" crossorigin href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css" />
  <style>
    :root {
      --bg: #09090b;
      --surface: #131316;
      --recessed: #0e0e11;
      --ctrl: #222228;
      --ctrl-hover: #2a2a32;
      --line: rgba(255, 255, 255, 0.07);
      --line-s: rgba(255, 255, 255, 0.14);
      --focus-line: rgba(255, 255, 255, 0.32);
      --header-bg: rgba(9, 9, 11, 0.9);
      --ink: #f4f4f5;
      --ink2: #a1a1aa;
      --muted: #71717a;
      --dim: #52525b;
      --cta-bg: #f4f4f5;
      --cta-ink: #09090b;
      --green: #30d158;
      --amber: #ff9f0a;
      --red: #ff453a;
      --vip: #38bdf8;
      --safe-top: env(safe-area-inset-top, 0px);
      --safe-bottom: env(safe-area-inset-bottom, 0px);
    }

    [data-theme="light"] {
      --bg: #f4f4f6;
      --surface: #ffffff;
      --recessed: #ececf0;
      --ctrl: #ececf0;
      --ctrl-hover: #e2e2e8;
      --line: rgba(9, 9, 11, 0.08);
      --line-s: rgba(9, 9, 11, 0.16);
      --focus-line: rgba(9, 9, 11, 0.36);
      --header-bg: rgba(244, 244, 246, 0.9);
      --ink: #09090b;
      --ink2: #3f3f46;
      --muted: #71717a;
      --dim: #a1a1aa;
      --cta-bg: #111113;
      --cta-ink: #fafafa;
      --green: #16a34a;
      --amber: #d97706;
      --red: #dc2626;
      --vip: #0284c7;
    }

    * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
    html { -webkit-font-smoothing: antialiased; -moz-osx-font-smoothing: grayscale; }
    html, body {
      margin: 0; padding: 0; height: 100%;
      background: var(--bg); color: var(--ink);
      font-family: "Pretendard Variable", Pretendard, -apple-system, BlinkMacSystemFont, sans-serif;
      line-height: 1.45;
      overflow: hidden;
    }
    button, input, select, textarea { font: inherit; color: inherit; }
    button { cursor: pointer; border: none; background: none; padding: 0; }
    .hidden { display: none !important; }

    /* Auth screen */
    .auth-wrap {
      height: 100dvh; display: flex; align-items: center; justify-content: center;
      padding: 24px;
    }
    .auth-box { width: 100%; max-width: 340px; }
    .auth-box h1 { margin: 0 0 6px; font-size: 22px; font-weight: 700; letter-spacing: -0.025em; }
    .auth-box .sub { margin: 0 0 18px; font-size: 13px; color: var(--muted); }

    /* App shell */
    #main-view {
      display: flex; flex-direction: column;
      height: 100dvh; width: 100%; overflow: hidden;
    }
    .header-sticky {
      flex-shrink: 0;
      background: var(--header-bg);
      backdrop-filter: blur(16px);
      -webkit-backdrop-filter: blur(16px);
      border-bottom: 1px solid var(--line);
    }
    .topbar {
      display: flex; justify-content: space-between; align-items: center; gap: 12px;
      max-width: 600px; margin: 0 auto;
      padding: calc(14px + var(--safe-top)) 16px 10px;
    }
    .topbar h1 { margin: 0; font-size: 19px; font-weight: 700; letter-spacing: -0.025em; }
    .sub {
      font-size: 12px; color: var(--muted); font-variant-numeric: tabular-nums;
      margin-top: 2px; display: flex; align-items: center; gap: 6px;
    }
    .dot { width: 6px; height: 6px; border-radius: 50%; background: var(--green); flex-shrink: 0; }
    .dot.err { background: var(--red); }

    /* Top Page Tabs */
    .tab-bar {
      display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px;
      max-width: 600px; margin: 0 auto;
      padding: 0 16px 10px;
    }
    .tab-btn {
      height: 34px; border-radius: 10px;
      font-size: 13px; font-weight: 600;
      color: var(--muted); background: var(--surface); border: 1px solid var(--line);
      transition: background-color 120ms, color 120ms, border-color 120ms;
    }
    .tab-btn.active {
      background: var(--cta-bg); color: var(--cta-ink); border-color: var(--cta-bg);
    }

    /* 3-Page Horizontal Swipe Pager */
    .pager {
      flex: 1; min-height: 0;
      display: flex; width: 100%;
      overflow-x: auto; overflow-y: hidden;
      scroll-snap-type: x mandatory;
      scroll-behavior: smooth;
      -webkit-overflow-scrolling: touch;
      scrollbar-width: none;
    }
    .pager::-webkit-scrollbar { display: none; }
    .pager-page {
      flex: 0 0 100%; width: 100%; height: 100%;
      overflow-y: auto; overflow-x: hidden;
      scroll-snap-align: start; scroll-snap-stop: always;
      -webkit-overflow-scrolling: touch;
    }
    .page-inner {
      max-width: 600px; margin: 0 auto;
      padding: 14px 14px calc(36px + var(--safe-bottom));
    }

    /* Cards & Controls */
    .card {
      background: var(--surface); border: 1px solid var(--line);
      border-radius: 18px; padding: 16px; margin-bottom: 12px;
    }
    .card-h {
      display: flex; justify-content: space-between; align-items: center;
      gap: 10px; margin-bottom: 12px;
    }
    .card-h h2 { margin: 0; font-size: 15px; font-weight: 700; letter-spacing: -0.015em; }
    .stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; }
    .stat {
      background: var(--recessed); border: 1px solid var(--line);
      border-radius: 12px; padding: 10px 6px; text-align: center;
    }
    .stat strong { display: block; font-size: 20px; font-weight: 700; font-variant-numeric: tabular-nums; }
    .stat span { font-size: 11px; color: var(--muted); }

    .row {
      display: flex; align-items: center; justify-content: space-between;
      gap: 12px; padding: 10px 0; border-bottom: 1px solid var(--line);
    }
    .row:last-child { border-bottom: none; padding-bottom: 0; }
    .row:first-of-type { padding-top: 0; }
    .lbl { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
    .lbl strong { font-size: 13.5px; font-weight: 600; }
    .lbl span { font-size: 11.5px; color: var(--muted); word-break: keep-all; }

    input[type="text"], input[type="password"], input[type="time"], input[type="number"], select, textarea {
      background: var(--recessed); border: 1px solid var(--line);
      border-radius: 10px; padding: 8px 10px; font-size: 13.5px; outline: none;
    }
    input:focus, select:focus, textarea:focus { border-color: var(--focus-line); }
    textarea {
      width: 100%; min-height: 76px; resize: vertical;
      font-family: ui-monospace, SFMono-Regular, monospace; font-size: 11.5px;
    }

    .btn {
      height: 38px; padding: 0 14px; border-radius: 10px;
      font-size: 13px; font-weight: 600;
      display: inline-flex; align-items: center; justify-content: center; gap: 6px;
      transition: transform 100ms, background-color 120ms;
    }
    .btn:active { transform: scale(0.97); }
    .btn-w { background: var(--cta-bg); color: var(--cta-ink); }
    .btn-g { background: var(--ctrl); color: var(--ink2); }
    .btn-g:active { background: var(--ctrl-hover); color: var(--ink); }
    .btn-full { width: 100%; height: 44px; font-size: 14px; }
    .btn-row { display: flex; gap: 8px; flex-wrap: wrap; }

    /* Switch */
    .sw { position: relative; width: 44px; height: 24px; flex-shrink: 0; display: inline-block; }
    .sw input { opacity: 0; width: 0; height: 0; }
    .sw i {
      position: absolute; inset: 0; border-radius: 999px;
      background: var(--ctrl); border: 1px solid var(--line);
      transition: background-color 150ms, border-color 150ms;
    }
    .sw i::before {
      content: ""; position: absolute; width: 18px; height: 18px; left: 2px; top: 2px;
      border-radius: 50%; background: var(--ink);
      transition: transform 150ms, background-color 150ms;
    }
    .sw input:checked + i { background: var(--cta-bg); border-color: var(--cta-bg); }
    .sw input:checked + i::before { transform: translateX(20px); background: var(--cta-ink); }

    /* VIP & Rules */
    .vip-row {
      display: flex; align-items: center; justify-content: space-between; gap: 8px;
      padding: 8px 10px; background: var(--recessed); border: 1px solid var(--line);
      border-radius: 10px; margin-bottom: 6px;
    }
    .vip-row:last-child { margin-bottom: 0; }
    .vip-name { font-size: 13.5px; font-weight: 600; word-break: break-all; }
    .vip-min { font-size: 12px; color: var(--green); font-weight: 600; margin-left: 6px; font-variant-numeric: tabular-nums; }
    .active-nick {
      height: 30px; padding: 0 10px; border-radius: 999px;
      background: var(--ctrl); color: var(--ink); font-size: 12px; font-weight: 600;
    }
    .active-nick.added { opacity: 0.45; }

    .rule {
      background: var(--recessed); border: 1px solid var(--line);
      border-radius: 12px; padding: 12px; margin-bottom: 8px;
    }
    .rule-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 8px; }
    .days { display: flex; gap: 4px; flex-wrap: wrap; margin-bottom: 8px; }
    .day {
      width: 32px; height: 30px; border-radius: 8px;
      background: var(--ctrl); color: var(--muted); font-size: 12px; font-weight: 600;
    }
    .day.on { background: var(--cta-bg); color: var(--cta-ink); }
    .times { display: flex; align-items: center; gap: 8px; }
    .bays { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 8px; }
    .bay-pill {
      height: 30px; padding: 0 10px; border-radius: 8px;
      background: var(--ctrl); color: var(--ink2); font-size: 12px; font-weight: 600;
      font-variant-numeric: tabular-nums;
    }
    .bay-pill.ex { background: rgba(255, 69, 58, 0.14); color: var(--red); text-decoration: line-through; }

    .mono {
      font-family: ui-monospace, SFMono-Regular, monospace; font-size: 11px; color: var(--ink2);
      word-break: break-all; background: var(--recessed); border: 1px solid var(--line);
      border-radius: 10px; padding: 8px 10px;
    }
    .logs {
      max-height: 260px; overflow-y: auto;
      font-family: ui-monospace, SFMono-Regular, monospace; font-size: 11.5px;
    }
    .log { padding: 5px 0; border-bottom: 1px solid var(--line); display: flex; gap: 8px; }
    .log:last-child { border-bottom: none; }
    .log .t { color: var(--dim); flex-shrink: 0; }
    .log .lv { flex-shrink: 0; font-weight: 700; width: 44px; }
    .lv.ERROR { color: var(--red); }
    .lv.ALERT { color: var(--amber); }
    .lv.SCHED { color: var(--green); }
    .lv.VIP { color: var(--vip); }
    .lv.INFO { color: var(--ink2); }

    .toast {
      position: fixed; left: 50%; bottom: calc(20px + var(--safe-bottom));
      transform: translateX(-50%);
      background: #18181b; border: 1px solid rgba(255, 255, 255, 0.14);
      color: #fafafa; padding: 10px 16px; border-radius: 14px;
      font-size: 13px; font-weight: 500; display: none; z-index: 99;
      max-width: calc(100vw - 28px); text-align: center; word-break: keep-all;
      box-shadow: 0 10px 28px rgba(0, 0, 0, 0.35);
    }
    .toast.show { display: block; }
  </style>
</head>
<body>
  <div id="auth-view" class="auth-wrap hidden">
    <div class="auth-box">
      <h1>GDR 워커 인증</h1>
      <p class="sub">Termux `.env`의 ADMIN_TOKEN을 입력하세요.</p>
      <input id="token-input" type="password" placeholder="관리자 토큰" style="width:100%;height:44px;margin-bottom:10px" />
      <button id="token-btn" class="btn btn-w btn-full">접속</button>
    </div>
  </div>

  <div id="main-view" class="hidden">
    <header class="header-sticky">
      <div class="topbar">
        <div>
          <h1 id="title">GDR 워커</h1>
          <div class="sub"><span id="dot" class="dot"></span><span id="meta">불러오는 중</span></div>
        </div>
        <button id="btn-reload" class="btn btn-g" style="height:34px;padding:0 12px;font-size:12.5px">새로고침</button>
      </div>
      <nav id="tab-bar" class="tab-bar" aria-label="워커 페이지">
        <button type="button" class="tab-btn active" data-page="0">현황 · VIP</button>
        <button type="button" class="tab-btn" data-page="1">스케줄러</button>
        <button type="button" class="tab-btn" data-page="2">알림 · 푸시</button>
      </nav>
    </header>

    <div id="pager" class="pager">
      <!-- Page 1: Overview, VIP Auto-Extend & Logs -->
      <section class="pager-page" aria-label="현황 및 VIP">
        <div class="page-inner">
          <div class="card">
            <div class="stats">
              <div class="stat"><strong id="c-use">0</strong><span>사용중</span></div>
              <div class="stat"><strong id="c-wait">0</strong><span>대기</span></div>
              <div class="stat"><strong id="c-idle">0</strong><span>사용전</span></div>
              <div class="stat"><strong id="c-off">0</strong><span>오프</span></div>
            </div>
          </div>

          <div class="card">
            <div class="card-h">
              <h2>특정 회원 자동 시간 맞춤 (기본 120분)</h2>
              <label class="sw"><input id="ae-en" type="checkbox" /><i></i></label>
            </div>
            <div class="row">
              <div class="lbl"><strong>연장 시 푸시 알림</strong><span>부족한 시간만 채워 목표 시간에 맞춤</span></div>
              <label class="sw"><input id="ae-notify" type="checkbox" /><i></i></label>
            </div>
            <div style="margin-top:10px">
              <div class="lbl" style="margin-bottom:6px"><strong>현재 이용 중인 회원 (눌러서 바로 등록)</strong></div>
              <div id="ae-active" class="bays"></div>
            </div>
            <div style="display:flex;gap:6px;margin-top:10px">
              <input id="ae-input" type="text" placeholder="회원 닉네임 정확히 입력" style="flex:1;min-width:0" />
              <select id="ae-min" style="width:96px">
                <option value="120" selected>총 120분</option>
                <option value="90">총 90분</option>
                <option value="150">총 150분</option>
                <option value="180">총 180분</option>
              </select>
              <button id="ae-add" class="btn btn-w" style="height:36px">추가</button>
            </div>
            <div id="ae-list" style="margin-top:10px"></div>
            <button id="btn-save-ae" class="btn btn-w btn-full" style="margin-top:12px">자동 연장 설정 저장</button>
          </div>

          <div class="card">
            <div class="card-h"><h2>최근 로그</h2><span id="last-run" style="font-size:11.5px;color:var(--muted)"></span></div>
            <div id="logs" class="logs"></div>
          </div>
        </div>
      </section>

      <!-- Page 2: Auto-Assign Scheduler -->
      <section class="pager-page" aria-label="자동 배정 스케줄러">
        <div class="page-inner">
          <div class="card">
            <div class="card-h">
              <h2>자동 배정 스케줄러</h2>
              <label class="sw"><input id="sc-en" type="checkbox" /><i></i></label>
            </div>
            <div class="row">
              <div class="lbl"><strong>감지 주기 (분)</strong><span>1분 이상 입력 가능</span></div>
              <input id="sc-int" type="number" min="1" max="120" style="width:80px;text-align:right" />
            </div>
            <div class="row">
              <div class="lbl"><strong>배정 상품</strong></div>
              <select id="sc-prod" style="max-width:190px"></select>
            </div>
            <div style="margin-top:12px">
              <div class="card-h" style="margin-bottom:8px">
                <span style="font-size:13px;font-weight:600">요일 · 시간 규칙 (KST)</span>
                <button id="btn-add-rule" class="btn btn-g" style="height:30px;padding:0 10px;font-size:12px">+ 규칙 추가</button>
              </div>
              <div id="rules"></div>
            </div>
            <div style="margin-top:10px">
              <div class="lbl"><strong>제외 타석</strong><span>탭하면 자동 배정에서 제외(취소선)</span></div>
              <div id="bays" class="bays"></div>
            </div>
            <div class="btn-row" style="margin-top:14px">
              <button id="btn-save" class="btn btn-w" style="flex:1">설정 저장</button>
              <button id="btn-dry" class="btn btn-g">대상 미리보기</button>
            </div>
          </div>
        </div>
      </section>

      <!-- Page 3: Alerts & Web Push -->
      <section class="pager-page" aria-label="알림 및 푸시">
        <div class="page-inner">
          <div class="card">
            <div class="card-h">
              <h2>종료 임박 알림 (웹 푸시)</h2>
              <label class="sw"><input id="al-en" type="checkbox" /><i></i></label>
            </div>
            <div class="row">
              <div class="lbl"><strong>알림 시점 (분)</strong><span>쉼표로 구분 (예: 10 또는 10,3)</span></div>
              <input id="al-min" type="text" style="width:110px;text-align:right" />
            </div>
            <div class="row">
              <div class="lbl"><strong>자동 배정 시 알림</strong><span>스케줄러가 배정하면 푸시</span></div>
              <label class="sw"><input id="al-assign" type="checkbox" /><i></i></label>
            </div>
            <div class="row">
              <div class="lbl"><strong>등록된 푸시 기기</strong><span id="sub-cnt">0대</span></div>
              <button id="btn-test-push" class="btn btn-g">테스트 발송</button>
            </div>
            <button id="btn-save-al" class="btn btn-w btn-full" style="margin-top:12px">알림 설정 저장</button>
          </div>

          <div class="card">
            <div class="card-h"><h2>기기 수동 등록 (VAPID)</h2></div>
            <div>
              <div class="lbl" style="margin-bottom:6px"><strong>VAPID 공개키</strong><span>리모콘 수동 등록 시 복사</span></div>
              <div style="display:flex;gap:6px">
                <div id="vapid-key" class="mono" style="flex:1"></div>
                <button id="btn-copy-vapid" class="btn btn-g" style="height:auto">복사</button>
              </div>
            </div>
            <div style="margin-top:12px">
              <div class="lbl" style="margin-bottom:6px"><strong>구독 JSON 수동 등록</strong><span>리모콘에서 복사한 JSON 붙여넣기</span></div>
              <textarea id="sub-json" placeholder='{"endpoint":"...","keys":{...}}'></textarea>
              <button id="btn-add-sub" class="btn btn-w btn-full" style="margin-top:8px;height:40px">기기 등록</button>
            </div>
          </div>
        </div>
      </section>
    </div>
  </div>

  <div id="toast" class="toast"></div>

  <script>
    const DAY_NAMES = ['일','월','화','수','목','금','토'];
    const $ = (id) => document.getElementById(id);

    // Theme sync from remote PWA (?theme=light|dark) -> persisted locally
    function applyThemeFromRemote() {
      const qs = new URLSearchParams(window.location.search).get('theme');
      let mode = localStorage.getItem('gdrpm_worker_theme') || 'dark';
      if (qs === 'light' || qs === 'dark') {
        mode = qs;
        localStorage.setItem('gdrpm_worker_theme', mode);
      }
      document.documentElement.dataset.theme = mode;
      const meta = document.querySelector('meta[name="theme-color"]');
      if (meta) meta.setAttribute('content', mode === 'light' ? '#f4f4f6' : '#09090b');
    }
    applyThemeFromRemote();

    let token = localStorage.getItem('gdrpm_worker_token') || '';
    let data = null;
    let rules = [];
    let excluded = new Set();
    let vipList = [];
    let activePage = 0;

    function toast(msg) {
      const el = $('toast');
      el.textContent = msg;
      el.classList.add('show');
      clearTimeout(el._t);
      el._t = setTimeout(() => el.classList.remove('show'), 2600);
    }

    function updateTabs(idx) {
      activePage = idx;
      for (const btn of $('tab-bar').querySelectorAll('.tab-btn')) {
        btn.classList.toggle('active', Number(btn.dataset.page) === idx);
      }
    }

    function goPage(idx, smooth = true) {
      const p = $('pager');
      p.scrollTo({ left: idx * p.clientWidth, behavior: smooth ? 'smooth' : 'auto' });
      updateTabs(idx);
    }

    $('tab-bar').onclick = (e) => {
      const btn = e.target.closest('.tab-btn');
      if (!btn) return;
      goPage(Number(btn.dataset.page));
    };

    let raf = 0;
    $('pager').addEventListener('scroll', () => {
      if (raf) return;
      raf = requestAnimationFrame(() => {
        raf = 0;
        const p = $('pager');
        const idx = Math.round(p.scrollLeft / (p.clientWidth || 1));
        if (idx !== activePage) updateTabs(idx);
      });
    }, { passive: true });

    async function api(path, opts = {}) {
      const headers = { 'Content-Type': 'application/json', ...(opts.headers || {}) };
      if (token) headers['X-Admin-Token'] = token;
      const res = await fetch(path, { ...opts, headers });
      if (res.status === 401) {
        $('main-view').classList.add('hidden');
        $('auth-view').classList.remove('hidden');
        throw new Error('인증 필요');
      }
      const json = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(json.error || `HTTP ${res.status}`);
      return json;
    }

    function renderRules() {
      $('rules').innerHTML = rules.map((r, i) => `
        <div class="rule">
          <div class="rule-top">
            <input type="text" value="${r.label || ''}" data-rl="${i}" style="width:120px;height:30px;padding:0 8px;font-size:12.5px" placeholder="규칙 이름" />
            <div style="display:flex;align-items:center;gap:8px">
              <label class="sw"><input type="checkbox" ${r.enabled ? 'checked' : ''} data-re="${i}" /><i></i></label>
              <button class="btn btn-g" data-rd="${i}" style="height:28px;padding:0 8px;font-size:11.5px;color:var(--red)">삭제</button>
            </div>
          </div>
          <div class="days">
            ${DAY_NAMES.map((dn, d) => `<button type="button" class="day ${(r.days||[]).includes(d)?'on':''}" data-rday="${i}-${d}">${dn}</button>`).join('')}
          </div>
          <div class="times">
            <input type="time" value="${r.start || '09:00'}" data-rs="${i}" />
            <span style="color:var(--muted)">~</span>
            <input type="time" value="${r.end || '21:00'}" data-rn="${i}" />
          </div>
        </div>
      `).join('');
    }

    function renderVip() {
      const lowerSet = new Set(vipList.map((v) => String(v.nickname || '').trim().toLowerCase()));
      const activeBays = (data.bays || []).filter((b) => b.status === 'in_use' && b.userNickName);
      $('ae-active').innerHTML = activeBays.length
        ? activeBays.map((b) => {
            const added = lowerSet.has(b.userNickName.toLowerCase());
            return `<button type="button" class="active-nick ${added ? 'added' : ''}" data-add-nick="${b.userNickName.replaceAll('"', '&quot;')}">${b.workName}번 · ${b.userNickName}${added ? ' ✓' : ' +'}</button>`;
          }).join('')
        : '<span style="font-size:12px;color:var(--muted)">현재 로그인된 회원 없음</span>';

      $('ae-list').innerHTML = vipList.length
        ? vipList.map((v, i) => {
            const target = v.targetMinutes || (v.minutes ? 60 + Number(v.minutes) : 120);
            return `
            <div class="vip-row">
              <div><span class="vip-name">${v.nickname}</span><span class="vip-min">총 ${target}분 맞춤</span></div>
              <button type="button" class="btn btn-g" data-del-vip="${i}" style="height:28px;padding:0 9px;font-size:11.5px;color:var(--red)">삭제</button>
            </div>
          `;
          }).join('')
        : '<span style="font-size:12px;color:var(--muted)">등록된 자동 연장 회원이 없습니다</span>';
    }

    function renderBays() {
      $('bays').innerHTML = (data.bays || []).map((b) => `
        <button type="button" class="bay-pill ${excluded.has(b.workName)?'ex':''}" data-bay="${b.workName}">${b.workName}번</button>
      `).join('') || '<span style="font-size:12px;color:var(--muted)">타석 정보 대기 중</span>';
    }

    async function load() {
      try {
        data = await api('/api/status');
        $('auth-view').classList.add('hidden');
        $('main-view').classList.remove('hidden');
        $('title').textContent = data.rgnName ? `${data.rgnName} 워커` : 'GDR 워커';
        $('dot').className = `dot ${data.lastError ? 'err' : ''}`;
        $('meta').textContent = data.lastError ? data.lastError : `KST ${data.nowKst.slice(11)} · ${data.activeRule ? `규칙 활성(${data.activeRule})` : '스케줄 대기'}`;
        $('c-use').textContent = data.counts.in_use;
        $('c-wait').textContent = data.counts.waiting;
        $('c-idle').textContent = data.counts.idle;
        $('c-off').textContent = data.counts.offline;

        const c = data.config;
        $('al-en').checked = !!c.alerts.enabled;
        $('al-min').value = (c.alerts.minutes || [10]).join(',');
        $('al-assign').checked = !!c.alerts.notifyOnAssign;
        $('sub-cnt').textContent = `${data.subscriptionsCount}대 등록됨`;
        $('vapid-key').textContent = data.vapidPublicKey;

        $('sc-en').checked = !!c.scheduler.enabled;
        $('sc-int').value = c.scheduler.intervalMinutes || 10;
        const prods = data.products || [];
        $('sc-prod').innerHTML = prods.map((p) => `<option value="${p.shopProductDetailSeq}">${p.shopProductName}</option>`).join('') || '<option value="">상품 없음</option>';
        if (c.scheduler.productSeq) $('sc-prod').value = String(c.scheduler.productSeq);
        else {
          const p60 = prods.find((p) => Number(p.trainingTime) === 60);
          if (p60) $('sc-prod').value = String(p60.shopProductDetailSeq);
        }

        rules = JSON.parse(JSON.stringify(c.scheduler.rules || []));
        excluded = new Set((c.scheduler.excludedBays || []).map(String));
        const ae = c.autoExtend || {};
        $('ae-en').checked = ae.enabled !== false;
        $('ae-notify').checked = ae.notifyOnExtend !== false;
        vipList = JSON.parse(JSON.stringify(ae.nicknames || []));
        renderVip();
        renderRules();
        renderBays();

        $('last-run').textContent = data.lastSchedulerRun ? `최근 실행 ${data.lastSchedulerRun}` : '';
        $('logs').innerHTML = (data.logs || []).map((l) => `<div class="log"><span class="t">${l.time}</span><span class="lv ${l.level}">${l.level}</span><span>${l.message}</span></div>`).join('') || '<span style="color:var(--muted)">로그 없음</span>';
      } catch (e) {
        if (e.message !== '인증 필요') toast(e.message);
      }
    }

    $('token-btn').onclick = () => {
      token = $('token-input').value.trim();
      localStorage.setItem('gdrpm_worker_token', token);
      load();
    };
    $('btn-reload').onclick = load;
    $('btn-copy-vapid').onclick = async () => {
      await navigator.clipboard.writeText($('vapid-key').textContent);
      toast('VAPID 공개키 복사됨');
    };
    $('btn-add-sub').onclick = async () => {
      try {
        const sub = JSON.parse($('sub-json').value.trim());
        await api('/api/subscribe', { method: 'POST', body: JSON.stringify(sub) });
        $('sub-json').value = '';
        toast('푸시 기기 등록 완료');
        load();
      } catch (e) { toast(e.message); }
    };
    $('btn-test-push').onclick = async () => {
      try {
        const r = await api('/api/test-push', { method: 'POST' });
        toast(`테스트 발송: 성공 ${r.sent} / 실패 ${r.failed}`);
      } catch (e) { toast(e.message); }
    };
    $('btn-add-rule').onclick = () => {
      rules.push({ id: `r_${Date.now()}`, label: '새 규칙', enabled: true, days: [1,2,3,4,5], start: '09:00', end: '21:00' });
      renderRules();
    };
    $('rules').onclick = (e) => {
      const rd = e.target.closest('[data-rday]');
      if (rd) {
        const [i, d] = rd.dataset.rday.split('-').map(Number);
        const set = new Set(rules[i].days || []);
        set.has(d) ? set.delete(d) : set.add(d);
        rules[i].days = [...set].sort();
        renderRules();
        return;
      }
      const del = e.target.closest('[data-rd]');
      if (del) { rules.splice(Number(del.dataset.rd), 1); renderRules(); }
    };
    $('rules').onchange = (e) => {
      const t = e.target;
      if (t.dataset.rl !== undefined) rules[t.dataset.rl].label = t.value;
      if (t.dataset.re !== undefined) rules[t.dataset.re].enabled = t.checked;
      if (t.dataset.rs !== undefined) rules[t.dataset.rs].start = t.value;
      if (t.dataset.rn !== undefined) rules[t.dataset.rn].end = t.value;
    };
    $('bays').onclick = (e) => {
      const b = e.target.closest('[data-bay]');
      if (!b) return;
      const name = b.dataset.bay;
      excluded.has(name) ? excluded.delete(name) : excluded.add(name);
      renderBays();
    };
    function addVipNick(nick, targetMins) {
      const clean = String(nick || '').trim();
      if (!clean) return;
      const t = Number(targetMins) || 120;
      const idx = vipList.findIndex((v) => String(v.nickname || '').trim().toLowerCase() === clean.toLowerCase());
      if (idx >= 0) vipList[idx] = { nickname: clean, targetMinutes: t };
      else vipList.push({ nickname: clean, targetMinutes: t });
      renderVip();
    }
    $('ae-add').onclick = () => {
      const v = $('ae-input').value.trim();
      if (!v) return;
      addVipNick(v, $('ae-min').value);
      $('ae-input').value = '';
      toast('목록에 추가됨 · 저장을 눌러 적용하세요');
    };
    $('ae-active').onclick = (e) => {
      const btn = e.target.closest('[data-add-nick]');
      if (!btn) return;
      addVipNick(btn.dataset.addNick, $('ae-min').value);
      toast(`${btn.dataset.addNick} 추가됨 · 저장을 눌러 적용하세요`);
    };
    $('ae-list').onclick = (e) => {
      const del = e.target.closest('[data-del-vip]');
      if (!del) return;
      vipList.splice(Number(del.dataset.delVip), 1);
      renderVip();
    };

    async function saveAllConfig() {
      const mins = $('al-min').value.split(',').map((x) => parseInt(x.trim(), 10)).filter((n) => n > 0 && n <= 120);
      const payload = {
        alerts: {
          enabled: $('al-en').checked,
          minutes: mins.length ? [...new Set(mins)].sort((a,b) => b-a) : [10],
          checkIntervalSec: data.config.alerts.checkIntervalSec || 30,
          notifyOnAssign: $('al-assign').checked,
          notifyOnError: true,
        },
        autoExtend: {
          enabled: $('ae-en').checked,
          defaultMinutes: 60,
          maxTotalMinutes: 120,
          notifyOnExtend: $('ae-notify').checked,
          nicknames: vipList,
        },
        scheduler: {
          enabled: $('sc-en').checked,
          intervalMinutes: Math.max(1, parseInt($('sc-int').value, 10) || 10),
          productSeq: $('sc-prod').value ? Number($('sc-prod').value) : null,
          excludedBays: [...excluded],
          rules,
        },
      };
      try {
        await api('/api/config', { method: 'PUT', body: JSON.stringify(payload) });
        toast('설정 저장 완료');
        load();
      } catch (e) { toast(e.message); }
    }

    $('btn-save').onclick = saveAllConfig;
    $('btn-save-ae').onclick = saveAllConfig;
    $('btn-save-al').onclick = saveAllConfig;
    $('btn-dry').onclick = async () => {
      try {
        const r = await api('/api/run-scheduler', { method: 'POST', body: JSON.stringify({ dryRun: true, force: true }) });
        toast(r.assigned.length ? `배정 대상: ${r.assigned.join(', ')}번 (${r.product})` : '현재 사용전(배정 가능) 타석 없음');
      } catch (e) { toast(e.message); }
    };

    load();
  </script>
</body>
</html>
"""
