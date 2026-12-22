import {
  addTime,
  assignMachine,
  extendSession,
  getMachines,
  getProducts,
  loadAuth,
  loadPrefs,
  login,
  logout,
  quitMachine,
  resendOtp,
  savePrefs,
  setAuthExpiredHandler,
  verifyOtp,
} from './api.js';

const POLL_INTERVAL_MS = 20000;
const SESSION_EXTEND_MS = 20 * 60 * 1000; // 20분마다 세션 연장 (1시간 자동 로그아웃 방지)
const MIN_ADD_MINUTES = -20;
const MAX_ADD_MINUTES = 60;
const STEP_MINUTES = 5;

const state = {
  auth: null,
  prefs: loadPrefs(),
  machines: [],
  products: [],
  filter: 'all',
  busyWorkNos: new Set(),
  lastSyncedAt: null,
  isFetching: false,
  pollTimer: null,
  tickTimer: null,
  extendTimer: null,
  toastTimer: null,
  toastUndoFn: null,
  pendingOtp: null,
  activeSheet: null,
  activePage: 0,
  selectedWorkNo: null,
  timeDelta: 20,
  lastRenderSig: '',
  sentAlerts: new Map(), // assignId -> Set<thresholdMin>
  activeAlerts: new Map(), // key(assignId-threshold) -> { workNo, workName, nick, endStr, threshold, remainMin }
};

const $ = (id) => document.getElementById(id);

const els = {
  loginView: $('login-view'),
  mainView: $('main-view'),
  pager: $('pager'),
  btnBackRemote: $('btn-back-remote'),
  settingTheme: $('setting-theme'),
  loginForm: $('login-form'),
  loginId: $('login-id'),
  loginPw: $('login-pw'),
  togglePw: $('toggle-pw'),
  rememberId: $('remember-id'),
  loginError: $('login-error'),
  loginSubmit: $('login-submit'),
  otpForm: $('otp-form'),
  otpDesc: $('otp-desc'),
  otpCode: $('otp-code'),
  otpError: $('otp-error'),
  otpSubmit: $('otp-submit'),
  otpResend: $('otp-resend'),
  otpBack: $('otp-back'),
  storeName: $('store-name'),
  syncRow: $('sync-row'),
  syncDot: $('sync-dot'),
  syncText: $('sync-text'),
  btnLayout: $('btn-layout'),
  btnRefresh: $('btn-refresh'),
  btnSettings: $('btn-settings'),
  filterBar: $('filter-bar'),
  cntAll: $('cnt-all'),
  cntInUse: $('cnt-in-use'),
  cntWaiting: $('cnt-waiting'),
  cntIdle: $('cnt-idle'),
  cntOffline: $('cnt-offline'),
  alertStack: $('alert-stack'),
  bayGrid: $('bay-grid'),
  emptyState: $('empty-state'),
  backdrop: $('sheet-backdrop'),
  sheetAssign: $('sheet-assign'),
  assignTitle: $('assign-title'),
  assignProductList: $('assign-product-list'),
  sheetTime: $('sheet-time'),
  timeTitle: $('time-title'),
  timeMeta: $('time-meta'),
  btnCopyNick: $('btn-copy-nick'),
  timeCurrentValue: $('time-current-value'),
  timeCurrentRange: $('time-current-range'),
  stepMinus: $('step-minus'),
  stepPlus: $('step-plus'),
  stepValue: $('step-value'),
  stepPreview: $('step-preview'),
  timePresets: $('time-presets'),
  btnTimeApply: $('btn-time-apply'),
  btnTimeQuit: $('btn-time-quit'),
  sheetQuit: $('sheet-quit'),
  quitTitle: $('quit-title'),
  quitDesc: $('quit-desc'),
  btnQuitConfirm: $('btn-quit-confirm'),
  sheetAssignConfirm: $('sheet-assign-confirm'),
  acTitle: $('ac-title'),
  acDesc: $('ac-desc'),
  btnAcOther: $('btn-ac-other'),
  btnAcConfirm: $('btn-ac-confirm'),
  settingAccount: $('setting-account'),
  settingFavProduct: $('setting-fav-product'),
  settingQuickAdd: $('setting-quick-add'),
  settingInstantAssign: $('setting-instant-assign'),
  settingSort: $('setting-sort'),
  settingAlertPreset: $('setting-alert-preset'),
  settingAlertSound: $('setting-alert-sound'),
  pushStatus: $('push-status'),
  settingWorkerUrl: $('setting-worker-url'),
  settingWorkerToken: $('setting-worker-token'),
  btnPushSubscribe: $('btn-push-subscribe'),
  linkWorkerShortcut: $('link-worker-shortcut'),
  settingWorkerShortcutSub: $('setting-worker-shortcut-sub'),
  settingVapidKey: $('setting-vapid-key'),
  btnPushManual: $('btn-push-manual'),
  manualSubWrap: $('manual-sub-wrap'),
  manualSubOutput: $('manual-sub-output'),
  btnCopySub: $('btn-copy-sub'),
  btnLogout: $('btn-logout'),
  toast: $('toast'),
  toastMsg: $('toast-msg'),
  toastAction: $('toast-action'),
};

function haptic(ms = 12) {
  if (typeof navigator !== 'undefined' && typeof navigator.vibrate === 'function') {
    navigator.vibrate(ms);
  }
}

function escapeHtml(str) {
  return String(str ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function maskNickname(nick) {
  if (!nick) return '게스트';
  return String(nick).trim() || '게스트';
}

function formatClock(isoStr) {
  if (!isoStr) return '';
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return '';
  const hh = String(d.getHours()).padStart(2, '0');
  const mm = String(d.getMinutes()).padStart(2, '0');
  return `${hh}:${mm}`;
}

function formatNowClock(date) {
  const hh = String(date.getHours()).padStart(2, '0');
  const mm = String(date.getMinutes()).padStart(2, '0');
  const ss = String(date.getSeconds()).padStart(2, '0');
  return `${hh}:${mm}:${ss}`;
}

function getRemainingSeconds(machine) {
  if (machine.expEndDate) {
    const endMs = Date.parse(machine.expEndDate);
    if (!Number.isNaN(endMs)) {
      return Math.max(0, Math.floor((endMs - Date.now()) / 1000));
    }
  }
  return Math.max(0, (Number(machine.remainMinutes) || 0) * 60);
}

function formatCountdown(totalSec) {
  if (totalSec <= 0) return '00:00';
  const h = Math.floor(totalSec / 3600);
  const m = Math.floor((totalSec % 3600) / 60);
  const s = totalSec % 60;
  const mm = String(m).padStart(2, '0');
  const ss = String(s).padStart(2, '0');
  return h > 0 ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

function getProgressPercent(machine, remainSec) {
  const totalSec = Math.max(60, (Number(machine.serviceTime) || 0) * 60);
  return Math.max(0, Math.min(100, Math.round((remainSec / totalSec) * 100)));
}

function getMachineState(machine) {
  if (!machine.alive) return { key: 'offline', label: '오프라인', canAssign: false, canTime: false, canQuit: false };
  const st = Number(machine.assignStatus);
  if (st === 2) return { key: 'in_use', label: '사용중', canAssign: false, canTime: true, canQuit: true };
  if (st === 1) return { key: 'waiting', label: '대기', canAssign: false, canTime: false, canQuit: true };
  if (st === 6) return { key: 'waiting', label: '로그인중', canAssign: false, canTime: false, canQuit: true };
  return { key: 'idle', label: '사용전', canAssign: true, canTime: false, canQuit: false };
}

function getUrgencyClass(machine) {
  if (!machine.alive || Number(machine.assignStatus) !== 2) return '';
  const sec = getRemainingSeconds(machine);
  if (sec <= 3 * 60) return 'urgent';
  if (sec <= 10 * 60) return 'soon';
  return '';
}

function getFavoriteProduct() {
  if (!state.products.length) return null;
  const found = state.products.find(
    (p) => Number(p.shopProductDetailSeq) === Number(state.prefs.favoriteProductSeq)
  );
  if (found) return found;
  const prod60 = state.products.find((p) => Number(p.trainingTime) === 60);
  return prod60 || state.products[0];
}

function shortProductLabel(product) {
  if (!product) return '배정';
  if (product.trainingTime) return `${product.trainingTime}분 배정`;
  return '빠른 배정';
}

function findMachine(workNo) {
  return state.machines.find((m) => Number(m.workNo) === Number(workNo));
}

function showToast(message, { type = '', actionLabel = '', onAction = null, duration = 2600 } = {}) {
  clearTimeout(state.toastTimer);
  state.toastUndoFn = onAction;
  els.toastMsg.textContent = message;
  els.toast.className = `toast ${type}`.trim();

  if (actionLabel && onAction) {
    els.toastAction.textContent = actionLabel;
    els.toastAction.classList.remove('hidden');
  } else {
    els.toastAction.classList.add('hidden');
  }

  state.toastTimer = setTimeout(() => {
    els.toast.classList.add('hidden');
    state.toastUndoFn = null;
  }, duration);
}

function setSyncStatus(mode, text) {
  els.syncDot.className = `sync-dot ${mode}`.trim();
  els.syncText.textContent = text;
}

/* ---------- View & Polling ---------- */
function showLoginView(message = '') {
  stopLoops();
  closeSheet();
  state.auth = null;
  state.machines = [];
  state.products = [];
  state.pendingOtp = null;
  state.lastRenderSig = '';
  state.sentAlerts.clear();
  state.activeAlerts.clear();
  els.bayGrid.innerHTML = '';
  els.alertStack.innerHTML = '';
  els.alertStack.classList.add('hidden');

  els.mainView.classList.add('hidden');
  els.loginView.classList.remove('hidden');
  els.otpForm.classList.add('hidden');
  els.loginForm.classList.remove('hidden');
  els.loginPw.value = '';
  els.otpCode.value = '';

  els.rememberId.checked = state.prefs.rememberId;
  els.loginId.value = state.prefs.rememberId ? state.prefs.savedUserId || '' : '';

  if (message) {
    els.loginError.textContent = message;
    els.loginError.classList.remove('hidden');
  } else {
    els.loginError.classList.add('hidden');
  }
}

async function showMainView(auth) {
  state.auth = auth;
  els.loginView.classList.add('hidden');
  els.mainView.classList.remove('hidden');
  els.storeName.textContent = auth.rgnName || 'GDR 매장';
  applyLayoutClass();
  goToPage(0, { smooth: false });
  syncSettingsUI();
  startLoops();

  await Promise.all([refreshMachines({ manual: true }), refreshProducts()]);
  syncSettingsUI();
}

function applyTheme(theme) {
  const mode = theme === 'light' ? 'light' : 'dark';
  document.documentElement.dataset.theme = mode;
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute('content', mode === 'light' ? '#f4f4f6' : '#09090b');
  if (els.settingTheme) {
    for (const btn of els.settingTheme.querySelectorAll('.seg-btn')) {
      const isAct = btn.dataset.themeVal === mode;
      btn.classList.toggle('active', isAct);
      btn.setAttribute('aria-checked', String(isAct));
    }
  }
  syncWorkerShortcutUI();
}

function goToPage(pageIdx, { smooth = true } = {}) {
  if (!els.pager) return;
  if (pageIdx === 1) syncSettingsUI();
  state.activePage = pageIdx;
  const x = pageIdx * els.pager.clientWidth;
  els.pager.scrollTo({ left: x, behavior: smooth ? 'smooth' : 'auto' });
}

function startLoops() {
  stopLoops();
  state.pollTimer = setInterval(() => {
    if (!document.hidden && state.auth) {
      refreshMachines();
    }
  }, POLL_INTERVAL_MS);

  state.tickTimer = setInterval(() => {
    if (!document.hidden && state.auth && state.machines.length) {
      updateLiveTimers();
    }
  }, 1000);

  state.extendTimer = setInterval(() => {
    if (!document.hidden && state.auth) {
      extendSession();
    }
  }, SESSION_EXTEND_MS);
}

function stopLoops() {
  clearInterval(state.pollTimer);
  clearInterval(state.tickTimer);
  clearInterval(state.extendTimer);
  state.pollTimer = null;
  state.tickTimer = null;
  state.extendTimer = null;
}

async function refreshProducts() {
  try {
    state.products = await getProducts();
    renderBays();
  } catch {
    // Non-fatal; will retry when opening assign sheet
  }
}

async function refreshMachines({ manual = false } = {}) {
  if (state.isFetching || !state.auth) return;
  state.isFetching = true;
  if (manual) els.btnRefresh.classList.add('spinning');
  setSyncStatus('loading', '동기화 중...');

  try {
    const list = await getMachines(state.prefs.orderField, state.prefs.orderType);
    state.machines = list;
    state.lastSyncedAt = new Date();
    renderCounts();
    renderBays();
    checkInAppAlerts();
    setSyncStatus('', `갱신 ${formatNowClock(state.lastSyncedAt)}`);
  } catch (err) {
    if (!err.authExpired) {
      setSyncStatus('error', '연결 오류 · 탭하여 재시도');
      if (manual) showToast(err.message || '타석 현황을 불러오지 못했습니다.', { type: 'error' });
    }
  } finally {
    state.isFetching = false;
    els.btnRefresh.classList.remove('spinning');
  }
}

/* ---------- Rendering ---------- */
function applyLayoutClass() {
  els.bayGrid.className = `bay-grid cols-${state.prefs.columns === 1 ? 1 : 2}`;
  els.btnLayout.innerHTML =
    state.prefs.columns === 1
      ? `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7" rx="1.5"></rect><rect x="14" y="3" width="7" height="7" rx="1.5"></rect><rect x="3" y="14" width="7" height="7" rx="1.5"></rect><rect x="14" y="14" width="7" height="7" rx="1.5"></rect></svg>`
      : `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="6" rx="1.5"></rect><rect x="3" y="14" width="18" height="6" rx="1.5"></rect></svg>`;
}

function renderCounts() {
  let inUse = 0;
  let waiting = 0;
  let idle = 0;
  let offline = 0;

  for (const m of state.machines) {
    const st = getMachineState(m).key;
    if (st === 'in_use') inUse++;
    else if (st === 'waiting') waiting++;
    else if (st === 'idle') idle++;
    else offline++;
  }

  els.cntAll.textContent = String(state.machines.length);
  els.cntInUse.textContent = String(inUse);
  els.cntWaiting.textContent = String(waiting);
  els.cntIdle.textContent = String(idle);
  els.cntOffline.textContent = String(offline);
}

function renderBays({ force = false } = {}) {
  const fav = getFavoriteProduct();
  const quickAdd = Number(state.prefs.quickAddMinutes) || 15;
  const filtered = state.machines.filter((m) => {
    if (state.filter === 'all') return true;
    return getMachineState(m).key === state.filter;
  });

  if (!filtered.length) {
    state.lastRenderSig = 'EMPTY';
    els.bayGrid.innerHTML = '';
    els.emptyState.classList.remove('hidden');
    return;
  }
  els.emptyState.classList.add('hidden');

  const sig = JSON.stringify({
    cols: state.prefs.columns,
    fav: fav ? fav.shopProductDetailSeq : null,
    quickAdd,
    busy: [...state.busyWorkNos].sort((a, b) => a - b),
    items: filtered.map((m) => [
      m.workNo,
      m.workName,
      m.alive,
      m.assignStatus,
      m.assignId,
      m.expEndDate,
      m.serviceTime,
      m.shopProductName,
      m.userNickName,
    ]),
  });

  if (!force && sig === state.lastRenderSig && els.bayGrid.children.length === filtered.length) {
    updateLiveTimers();
    return;
  }
  state.lastRenderSig = sig;

  const html = filtered
    .map((m) => {
      const st = getMachineState(m);
      const urgency = getUrgencyClass(m);
      const isBusy = state.busyWorkNos.has(Number(m.workNo));
      const bayLabel = escapeHtml(m.workName || m.intWorkName || m.workNo);

      let bodyHtml = '';
      if (st.key === 'in_use') {
        const sec = getRemainingSeconds(m);
        const pct = getProgressPercent(m, sec);
        const endStr = formatClock(m.expEndDate);
        const nick = escapeHtml(maskNickname(m.userNickName));
        bodyHtml = `
          <div class="bay-timer" data-timer="${m.workNo}">${formatCountdown(sec)}</div>
          <div class="bay-meta">${endStr ? `${endStr} 종료 · ` : ''}${nick}</div>
          <div class="bay-progress"><div class="bay-progress-fill" data-prog="${m.workNo}" style="width:${pct}%"></div></div>
        `;
      } else if (st.key === 'waiting') {
        const prod = escapeHtml(m.shopProductName || '상품 배정됨');
        bodyHtml = `
          <div class="bay-product">${prod}</div>
          <div class="bay-meta">${st.label === '로그인중' ? '로그인 진행 중' : '시작 대기'}</div>
        `;
      } else if (st.key === 'idle') {
        bodyHtml = `
          <div class="bay-status-text">비어있음</div>
          <div class="bay-meta">${fav ? escapeHtml(fav.shopProductName) : '상품 선택'}</div>
        `;
      } else {
        bodyHtml = `
          <div class="bay-status-text">전원 꺼짐</div>
        `;
      }

      let actionsHtml = '';
      if (st.canAssign) {
        actionsHtml = `
          <button type="button" class="act-btn act-assign" data-act="quick-assign" data-work="${m.workNo}">
            ${escapeHtml(shortProductLabel(fav))}
          </button>
        `;
      } else if (st.canTime) {
        actionsHtml = `
          <button type="button" class="act-btn act-primary" data-act="quick-add" data-work="${m.workNo}">
            +${quickAdd}분
          </button>
          <button type="button" class="act-btn act-subtle" data-act="open-time" data-work="${m.workNo}">
            조정
          </button>
          ${
            state.prefs.columns === 1
              ? `<button type="button" class="act-btn act-subtle" data-act="open-quit" data-work="${m.workNo}">종료</button>`
              : ''
          }
        `;
      } else if (st.canQuit) {
        actionsHtml = `
          <button type="button" class="act-btn act-subtle" data-act="open-quit" data-work="${m.workNo}">
            ${Number(m.assignStatus) === 1 ? '배정 취소' : '종료'}
          </button>
        `;
      }

      return `
        <article class="bay-card status-${st.key} ${urgency} ${isBusy ? 'busy' : ''}" data-work-card="${m.workNo}">
          <div class="bay-main">
            <div class="bay-head">
              <div class="bay-num">${bayLabel}<small>번</small></div>
              <span class="status-tag ${st.key} ${urgency}"><span class="status-dot"></span>${st.label}</span>
            </div>
            <div class="bay-body" data-act="card-body" data-work="${m.workNo}">
              ${bodyHtml}
            </div>
          </div>
          ${actionsHtml ? `<div class="bay-actions">${actionsHtml}</div>` : ''}
        </article>
      `;
    })
    .join('');

  els.bayGrid.innerHTML = html;
}

function updateLiveTimers() {
  for (const m of state.machines) {
    if (!m.alive || Number(m.assignStatus) !== 2) continue;
    const sec = getRemainingSeconds(m);
    const timerEl = els.bayGrid.querySelector(`[data-timer="${m.workNo}"]`);
    if (timerEl) {
      timerEl.textContent = formatCountdown(sec);
    }
    const progEl = els.bayGrid.querySelector(`[data-prog="${m.workNo}"]`);
    if (progEl) {
      progEl.style.width = `${getProgressPercent(m, sec)}%`;
    }
    const cardEl = els.bayGrid.querySelector(`[data-work-card="${m.workNo}"]`);
    if (cardEl) {
      const isUrgent = sec <= 3 * 60;
      const isSoon = sec > 3 * 60 && sec <= 10 * 60;
      cardEl.classList.toggle('urgent', isUrgent);
      cardEl.classList.toggle('soon', isSoon);
      const tagEl = cardEl.querySelector('.status-tag');
      if (tagEl) {
        tagEl.classList.toggle('urgent', isUrgent);
        tagEl.classList.toggle('soon', isSoon);
      }
    }
  }

  if (state.activeSheet === els.sheetTime && state.selectedWorkNo != null) {
    const m = findMachine(state.selectedWorkNo);
    if (m && m.alive && Number(m.assignStatus) === 2) {
      els.timeCurrentValue.textContent = formatCountdown(getRemainingSeconds(m));
    }
  }
  checkInAppAlerts();
}

function playAlertChime() {
  if (!state.prefs.alertSound) return;
  haptic([100, 60, 100]);
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    const now = ctx.currentTime;
    const notes = [880, 1174.66];
    notes.forEach((freq, idx) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(freq, now + idx * 0.14);
      gain.gain.setValueAtTime(0.001, now + idx * 0.14);
      gain.gain.exponentialRampToValueAtTime(0.12, now + idx * 0.14 + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.001, now + idx * 0.14 + 0.28);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now + idx * 0.14);
      osc.stop(now + idx * 0.14 + 0.3);
    });
    setTimeout(() => ctx.close().catch(() => {}), 700);
  } catch {
    // Ignore autoplay restrictions before first user gesture
  }
}

function getAlertThresholds() {
  const preset = String(state.prefs.alertPreset || 'off');
  if (preset === 'off') return [];
  return preset
    .split(',')
    .map((x) => parseInt(x.trim(), 10))
    .filter((n) => n > 0)
    .sort((a, b) => b - a);
}

function checkInAppAlerts() {
  const thresholds = getAlertThresholds();
  if (!thresholds.length) {
    if (state.activeAlerts.size) {
      state.activeAlerts.clear();
      renderAlertStack();
    }
    return;
  }

  const activeIds = new Set();
  let changed = false;
  let shouldChime = false;

  for (const m of state.machines) {
    if (!m.alive || Number(m.assignStatus) !== 2 || !m.assignId) continue;
    const id = String(m.assignId);
    activeIds.add(id);

    const sec = getRemainingSeconds(m);
    const remainMin = Math.ceil(sec / 60);
    let sent = state.sentAlerts.get(id);
    if (!sent) {
      sent = new Set();
      state.sentAlerts.set(id, sent);
    }

    // Reset if extended above threshold + 1 min
    for (const prev of [...sent]) {
      if (remainMin > prev + 1) {
        sent.delete(prev);
        if (state.activeAlerts.delete(`${id}-${prev}`)) changed = true;
      }
    }

    for (const t of thresholds) {
      if (sec > 0 && remainMin <= t && !sent.has(t)) {
        sent.add(t);
        state.activeAlerts.set(`${id}-${t}`, {
          key: `${id}-${t}`,
          assignId: id,
          workNo: Number(m.workNo),
          workName: String(m.workName || m.workNo),
          nick: maskNickname(m.userNickName),
          endStr: formatClock(m.expEndDate),
          threshold: t,
          remainMin,
        });
        changed = true;
        shouldChime = true;
        break;
      }
    }
  }

  for (const id of [...state.sentAlerts.keys()]) {
    if (!activeIds.has(id)) state.sentAlerts.delete(id);
  }
  for (const [key, item] of [...state.activeAlerts.entries()]) {
    if (!activeIds.has(item.assignId)) {
      state.activeAlerts.delete(key);
      changed = true;
    }
  }

  if (changed) renderAlertStack();
  if (shouldChime) playAlertChime();
}

function renderAlertStack() {
  const items = [...state.activeAlerts.values()];
  if (!items.length) {
    els.alertStack.innerHTML = '';
    els.alertStack.classList.add('hidden');
    return;
  }
  const quickAdd = Number(state.prefs.quickAddMinutes) || 15;
  els.alertStack.classList.remove('hidden');
  els.alertStack.innerHTML = items
    .map(
      (a) => `
      <div class="alert-card ${a.threshold <= 3 ? 'urgent' : ''}" data-alert-key="${escapeHtml(a.key)}">
        <div class="alert-info" data-act="open-time" data-work="${a.workNo}">
          <div class="alert-title"><span class="alert-dot"></span>${escapeHtml(a.workName)}번 타석 · ${a.remainMin}분 남음</div>
          <div class="alert-sub">${escapeHtml(a.nick)}${a.endStr ? ` · ${a.endStr} 종료` : ''}</div>
        </div>
        <div class="alert-btns">
          <button type="button" class="alert-btn-add" data-alert-add="${a.workNo}" data-alert-dismiss="${escapeHtml(a.key)}">+${quickAdd}분</button>
          <button type="button" class="alert-btn-x" data-alert-dismiss="${escapeHtml(a.key)}" aria-label="알림 닫기">
            <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>
          </button>
        </div>
      </div>
    `
    )
    .join('');
}

function urlBase64ToUint8Array(base64String) {
  const padding = '='.repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replaceAll('-', '+').replaceAll('_', '/');
  const rawData = atob(base64);
  const outputArray = new Uint8Array(rawData.length);
  for (let i = 0; i < rawData.length; ++i) outputArray[i] = rawData.charCodeAt(i);
  return outputArray;
}

async function createPushSubscription(vapidPublicKey) {
  if (!('serviceWorker' in navigator) || !('PushManager' in window)) {
    throw new Error('이 브라우저에서는 웹 푸시를 지원하지 않습니다. (아이폰은 홈 화면에 추가 필요)');
  }
  const perm = await Notification.requestPermission();
  if (perm !== 'granted') {
    throw new Error('알림 권한이 거부되었습니다. 기기 설정에서 허용해 주세요.');
  }
  const reg = await navigator.serviceWorker.ready;
  let sub = await reg.pushManager.getSubscription();
  const appKey = urlBase64ToUint8Array(vapidPublicKey.trim());
  if (sub && sub.options && sub.options.applicationServerKey) {
    const existing = new Uint8Array(sub.options.applicationServerKey);
    const same = existing.length === appKey.length && existing.every((b, i) => b === appKey[i]);
    if (same) return sub.toJSON();
    await sub.unsubscribe();
  } else if (sub) {
    await sub.unsubscribe();
  }
  sub = await reg.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: appKey,
  });
  return sub.toJSON();
}

/* ---------- Sheets ---------- */
function openSheet(sheetEl) {
  closeSheet();
  state.activeSheet = sheetEl;
  els.backdrop.classList.remove('hidden');
  sheetEl.classList.remove('hidden');
}

function closeSheet() {
  if (state.activeSheet) {
    state.activeSheet.classList.add('hidden');
    state.activeSheet = null;
  }
  els.backdrop.classList.add('hidden');
}

async function openAssignSheet(workNo) {
  const m = findMachine(workNo);
  if (!m) return;
  state.selectedWorkNo = Number(workNo);
  els.assignTitle.textContent = `${m.workName}번 타석 배정`;

  if (!state.products.length) {
    els.assignProductList.innerHTML = '<p class="sheet-hint">상품 목록을 불러오는 중...</p>';
    openSheet(els.sheetAssign);
    await refreshProducts();
  } else {
    openSheet(els.sheetAssign);
  }

  renderAssignProducts();
}

function renderAssignProducts() {
  if (!state.products.length) {
    els.assignProductList.innerHTML = '<p class="sheet-hint">활성화된 상품이 없습니다. GDR Manager에서 상품을 먼저 설정해 주세요.</p>';
    return;
  }
  const fav = getFavoriteProduct();
  els.assignProductList.innerHTML = state.products
    .map((p) => {
      const isFav = fav && Number(fav.shopProductDetailSeq) === Number(p.shopProductDetailSeq);
      const price = p.shopProductPrice != null ? `${Number(p.shopProductPrice).toLocaleString('ko-KR')}원` : '';
      return `
        <div class="product-row">
          <button type="button" class="product-pick" data-pick-product="${p.shopProductDetailSeq}">
            <div>
              <strong>${escapeHtml(p.shopProductName)}</strong>
              <span>${p.trainingTime ? `${p.trainingTime}분` : ''}</span>
            </div>
            <span class="product-price">${escapeHtml(price)}</span>
          </button>
          <button type="button" class="fav-btn ${isFav ? 'is-fav' : ''}" data-fav-product="${p.shopProductDetailSeq}" aria-label="기본 상품으로 지정">
            ${isFav ? '★' : '☆'}
          </button>
        </div>
      `;
    })
    .join('');
}

function openAssignConfirmSheet(workNo, product) {
  const m = findMachine(workNo);
  if (!m || !product) return;
  state.selectedWorkNo = Number(workNo);
  els.acTitle.textContent = `${m.workName}번 타석 빠른 배정`;
  els.acDesc.innerHTML = `<strong>${escapeHtml(product.shopProductName)}</strong> 상품으로 배정할까요?`;
  openSheet(els.sheetAssignConfirm);
}

function openTimeSheet(workNo) {
  const m = findMachine(workNo);
  if (!m) return;
  state.selectedWorkNo = Number(workNo);
  state.timeDelta = 20;

  const nick = maskNickname(m.userNickName);
  const prod = m.shopProductName || '';
  els.timeTitle.textContent = `${m.workName}번 타석 관리`;
  els.timeMeta.textContent = `${nick}${prod ? ` · ${prod}` : ''}`;
  const hasRealNick = Boolean(m.userNickName && String(m.userNickName).trim());
  els.btnCopyNick.classList.toggle('hidden', !hasRealNick);
  els.btnCopyNick.dataset.nick = hasRealNick ? String(m.userNickName).trim() : '';
  els.timeCurrentValue.textContent = formatCountdown(getRemainingSeconds(m));
  const start = formatClock(m.startDate);
  const end = formatClock(m.expEndDate);
  els.timeCurrentRange.textContent = start && end ? `${start} ~ ${end} (총 ${m.serviceTime || 0}분)` : '';

  updateTimeStepperUI();
  openSheet(els.sheetTime);
}

function updateTimeStepperUI() {
  const v = state.timeDelta;
  els.stepValue.textContent = `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v)}분`;
  els.stepValue.className = `step-value ${v < 0 ? 'neg' : ''}`.trim();
  els.stepMinus.disabled = v <= MIN_ADD_MINUTES;
  els.stepPlus.disabled = v >= MAX_ADD_MINUTES;
  els.btnTimeApply.disabled = v === 0;
  els.btnTimeApply.textContent =
    v === 0 ? '시간을 선택하세요' : `${v > 0 ? '+' : '−'}${Math.abs(v)}분 적용하기`;

  const m = state.selectedWorkNo != null ? findMachine(state.selectedWorkNo) : null;
  if (m && m.expEndDate && v !== 0) {
    const curEnd = Date.parse(m.expEndDate);
    if (!Number.isNaN(curEnd)) {
      const newEnd = new Date(curEnd + v * 60 * 1000);
      els.stepPreview.textContent = `예상 종료 ${formatClock(m.expEndDate)} → ${formatClock(newEnd.toISOString())}`;
    } else {
      els.stepPreview.textContent = '−20분 ~ +60분';
    }
  } else {
    els.stepPreview.textContent = '−20분 ~ +60분 (5분 단위)';
  }

  for (const btn of els.timePresets.querySelectorAll('.preset-btn')) {
    btn.classList.toggle('selected', Number(btn.dataset.min) === v);
  }
}

function openQuitSheet(workNo) {
  const m = findMachine(workNo);
  if (!m) return;
  state.selectedWorkNo = Number(workNo);
  const isWaiting = Number(m.assignStatus) === 1;
  const nick = maskNickname(m.userNickName);
  els.quitTitle.textContent = `${m.workName}번 타석 종료`;
  els.quitDesc.innerHTML = isWaiting
    ? `대기 중인 <strong>${escapeHtml(m.workName)}번 타석</strong> 배정을 취소할까요?`
    : `현재 <strong>${escapeHtml(nick)}</strong> 님이 이용 중인 <strong>${escapeHtml(m.workName)}번 타석</strong>을 종료할까요?`;
  els.btnQuitConfirm.textContent = isWaiting ? '배정 취소' : '연습 종료';
  openSheet(els.sheetQuit);
}

function syncSettingsUI() {
  const auth = state.auth;
  els.settingAccount.textContent = `${auth?.userId || ''}${auth?.managerTypeName ? ` (${auth.managerTypeName})` : ''}`;

  const fav = getFavoriteProduct();
  if (state.products.length) {
    els.settingFavProduct.innerHTML = state.products
      .map(
        (p) =>
          `<option value="${p.shopProductDetailSeq}" ${
            fav && Number(fav.shopProductDetailSeq) === Number(p.shopProductDetailSeq) ? 'selected' : ''
          }>${escapeHtml(p.shopProductName)}</option>`
      )
      .join('');
    els.settingFavProduct.disabled = false;
  } else {
    els.settingFavProduct.innerHTML = '<option value="">상품 없음</option>';
    els.settingFavProduct.disabled = true;
  }

  els.settingQuickAdd.value = String(state.prefs.quickAddMinutes || 15);
  els.settingInstantAssign.checked = Boolean(state.prefs.instantAssign);
  els.settingSort.value = `${state.prefs.orderField}-${state.prefs.orderType}`;
  els.settingAlertPreset.value = state.prefs.alertPreset || '10';
  els.settingAlertSound.checked = Boolean(state.prefs.alertSound);
  els.settingWorkerUrl.value = state.prefs.workerUrl || '';
  els.settingWorkerToken.value = state.prefs.workerToken || '';
  els.settingVapidKey.value = state.prefs.manualVapidKey || '';
  applyTheme(state.prefs.theme || 'dark');
  syncWorkerShortcutUI();
}

function syncWorkerShortcutUI() {
  if (!els.linkWorkerShortcut || !els.settingWorkerShortcutSub) return;
  const url = (state.prefs.workerUrl || '').trim();
  const theme = state.prefs.theme === 'light' ? 'light' : 'dark';
  if (url) {
    try {
      const u = new URL(url);
      u.searchParams.set('theme', theme);
      els.linkWorkerShortcut.href = u.toString();
    } catch {
      els.linkWorkerShortcut.href = `${url}${url.includes('?') ? '&' : '?'}theme=${theme}`;
    }
    els.settingWorkerShortcutSub.textContent = url.replace(/^https?:\/\//, '');
  } else {
    els.linkWorkerShortcut.href = '#';
    els.settingWorkerShortcutSub.textContent = '아래에 워커 주소를 먼저 입력하세요';
  }
}

/* ---------- Actions ---------- */
async function withBusy(workNo, fn) {
  const id = Number(workNo);
  if (state.busyWorkNos.has(id)) return;
  state.busyWorkNos.add(id);
  renderBays();
  try {
    await fn();
  } finally {
    state.busyWorkNos.delete(id);
    renderBays();
  }
}

async function runAssign(workNo, shopProductDetailSeq, productName = '') {
  const m = findMachine(workNo);
  if (!m) return;
  closeSheet();
  haptic(15);

  await withBusy(workNo, async () => {
    try {
      await assignMachine(m.workNo, shopProductDetailSeq);
      showToast(`${m.workName}번 타석 배정 완료${productName ? ` (${productName})` : ''}`, { type: 'success' });
      await refreshMachines();
    } catch (err) {
      if (!err.authExpired) showToast(err.message || '배정에 실패했습니다.', { type: 'error' });
    }
  });
}

async function runAddTime(workNo, minutes, { allowUndo = false } = {}) {
  const m = findMachine(workNo);
  if (!m || !m.assignId) return;
  closeSheet();
  haptic(15);

  await withBusy(workNo, async () => {
    try {
      await addTime(m.workNo, m.assignId, minutes);
      const sign = minutes > 0 ? '+' : '';
      const canUndo = allowUndo && minutes > 0 && -minutes >= MIN_ADD_MINUTES;
      showToast(`${m.workName}번 타석 ${sign}${minutes}분 적용됨`, {
        type: 'success',
        duration: canUndo ? 5000 : 2600,
        actionLabel: canUndo ? `되돌리기 (-${minutes}분)` : '',
        onAction: canUndo ? () => runAddTime(workNo, -minutes, { allowUndo: false }) : null,
      });
      await refreshMachines();
    } catch (err) {
      if (!err.authExpired) showToast(err.message || '시간 조정에 실패했습니다.', { type: 'error' });
    }
  });
}

async function runQuit(workNo) {
  const m = findMachine(workNo);
  if (!m || !m.assignId) return;
  closeSheet();
  haptic(25);

  await withBusy(workNo, async () => {
    try {
      await quitMachine(m.workNo, m.assignId, m.assignStatus);
      showToast(`${m.workName}번 타석 종료 완료`, { type: 'success' });
      await refreshMachines();
    } catch (err) {
      if (!err.authExpired) showToast(err.message || '종료에 실패했습니다.', { type: 'error' });
    }
  });
}

/* ---------- Events ---------- */
function bindEvents() {
  setAuthExpiredHandler((msg) => {
    showLoginView(msg);
  });

  els.togglePw.addEventListener('click', () => {
    const isPw = els.loginPw.type === 'password';
    els.loginPw.type = isPw ? 'text' : 'password';
    els.togglePw.textContent = isPw ? '숨김' : '보기';
  });

  els.loginForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const userId = els.loginId.value.trim();
    const password = els.loginPw.value;
    if (!userId || !password) return;

    els.loginError.classList.add('hidden');
    els.loginSubmit.disabled = true;
    els.loginSubmit.textContent = '로그인 중...';

    try {
      const remember = els.rememberId.checked;
      state.prefs = savePrefs({
        rememberId: remember,
        savedUserId: remember ? userId : '',
      });

      const result = await login(userId, password);
      if (result.otpRequired) {
        state.pendingOtp = result;
        els.otpDesc.textContent = `${result.otpMaskedPhone || '등록된 번호'}로 전송된 인증번호를 입력해 주세요.`;
        els.loginForm.classList.add('hidden');
        els.otpForm.classList.remove('hidden');
        els.otpCode.focus();
      } else {
        await showMainView(result.auth);
      }
    } catch (err) {
      els.loginError.textContent = err.message || '로그인에 실패했습니다.';
      els.loginError.classList.remove('hidden');
    } finally {
      els.loginSubmit.disabled = false;
      els.loginSubmit.textContent = '로그인';
    }
  });

  els.otpForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!state.pendingOtp) return;
    els.otpError.classList.add('hidden');
    els.otpSubmit.disabled = true;
    try {
      const result = await verifyOtp({
        userId: state.pendingOtp.userId,
        otpAuthKey: state.pendingOtp.otpAuthKey,
        otpCode: els.otpCode.value,
      });
      await showMainView(result.auth);
    } catch (err) {
      els.otpError.textContent = err.message || '인증에 실패했습니다.';
      els.otpError.classList.remove('hidden');
    } finally {
      els.otpSubmit.disabled = false;
    }
  });

  els.otpResend.addEventListener('click', async () => {
    if (!state.pendingOtp) return;
    try {
      const res = await resendOtp({
        userId: state.pendingOtp.userId,
        otpAuthKey: state.pendingOtp.otpAuthKey,
      });
      if (res.otpAuthKey) state.pendingOtp.otpAuthKey = res.otpAuthKey;
      showToast('인증번호를 재전송했습니다.');
    } catch (err) {
      showToast(err.message || '재전송에 실패했습니다.', { type: 'error' });
    }
  });

  els.otpBack.addEventListener('click', () => {
    state.pendingOtp = null;
  state.lastRenderSig = '';
  state.sentAlerts.clear();
  state.activeAlerts.clear();
  els.bayGrid.innerHTML = '';
  els.alertStack.innerHTML = '';
  els.alertStack.classList.add('hidden');
    els.otpForm.classList.add('hidden');
    els.loginForm.classList.remove('hidden');
  });

  els.btnRefresh.addEventListener('click', () => {
    haptic(10);
    refreshMachines({ manual: true });
    extendSession();
  });

  els.syncRow.addEventListener('click', () => {
    refreshMachines({ manual: true });
  });

  els.btnLayout.addEventListener('click', () => {
    haptic(10);
    state.prefs = savePrefs({ columns: state.prefs.columns === 1 ? 2 : 1 });
    applyLayoutClass();
    renderBays();
  });

  els.btnSettings.addEventListener('click', () => {
    haptic(10);
    goToPage(1);
  });

  els.btnBackRemote.addEventListener('click', () => {
    haptic(10);
    goToPage(0);
  });

  let scrollRaf = 0;
  els.pager.addEventListener('scroll', () => {
    if (scrollRaf) return;
    scrollRaf = requestAnimationFrame(() => {
      scrollRaf = 0;
      const w = els.pager.clientWidth || 1;
      const idx = Math.round(els.pager.scrollLeft / w);
      if (idx !== state.activePage) {
        state.activePage = idx;
        if (idx === 1) syncSettingsUI();
      }
    });
  }, { passive: true });

  els.settingTheme.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-theme-val]');
    if (!btn) return;
    haptic(10);
    const theme = btn.dataset.themeVal === 'light' ? 'light' : 'dark';
    state.prefs = savePrefs({ theme });
    applyTheme(theme);
  });

  els.filterBar.addEventListener('click', (e) => {
    const chip = e.target.closest('.chip');
    if (!chip) return;
    state.filter = chip.dataset.filter;
    for (const c of els.filterBar.querySelectorAll('.chip')) {
      c.classList.toggle('active', c === chip);
    }
    renderBays();
  });

  els.bayGrid.addEventListener('click', (e) => {
    const target = e.target.closest('[data-act]');
    if (!target) return;
    const act = target.dataset.act;
    const workNo = Number(target.dataset.work);
    const m = findMachine(workNo);
    if (!m) return;
    const st = getMachineState(m);

    if (act === 'quick-assign') {
      const fav = getFavoriteProduct();
      if (!fav) {
        openAssignSheet(workNo);
      } else if (state.prefs.instantAssign) {
        runAssign(workNo, fav.shopProductDetailSeq, fav.shopProductName);
      } else {
        openAssignConfirmSheet(workNo, fav);
      }
    } else if (act === 'quick-add') {
      runAddTime(workNo, Number(state.prefs.quickAddMinutes) || 15, { allowUndo: true });
    } else if (act === 'open-time') {
      openTimeSheet(workNo);
    } else if (act === 'open-quit') {
      openQuitSheet(workNo);
    } else if (act === 'card-body') {
      if (st.canAssign) openAssignSheet(workNo);
      else if (st.canTime) openTimeSheet(workNo);
      else if (st.canQuit) openQuitSheet(workNo);
    }
  });

  // Assign sheet delegation
  els.assignProductList.addEventListener('click', (e) => {
    const pick = e.target.closest('[data-pick-product]');
    if (pick && state.selectedWorkNo != null) {
      const seq = Number(pick.dataset.pickProduct);
      const prod = state.products.find((p) => Number(p.shopProductDetailSeq) === seq);
      runAssign(state.selectedWorkNo, seq, prod?.shopProductName || '');
      return;
    }
    const favBtn = e.target.closest('[data-fav-product]');
    if (favBtn) {
      const seq = Number(favBtn.dataset.favProduct);
      state.prefs = savePrefs({ favoriteProductSeq: seq });
      renderAssignProducts();
      renderBays();
      showToast('기본 원터치 상품이 변경되었습니다.');
    }
  });

  els.btnAcOther.addEventListener('click', () => {
    if (state.selectedWorkNo != null) openAssignSheet(state.selectedWorkNo);
  });

  els.btnAcConfirm.addEventListener('click', () => {
    const fav = getFavoriteProduct();
    if (state.selectedWorkNo != null && fav) {
      runAssign(state.selectedWorkNo, fav.shopProductDetailSeq, fav.shopProductName);
    }
  });

  // Time sheet
  els.stepMinus.addEventListener('click', () => {
    state.timeDelta = Math.max(MIN_ADD_MINUTES, state.timeDelta - STEP_MINUTES);
    updateTimeStepperUI();
  });

  els.stepPlus.addEventListener('click', () => {
    state.timeDelta = Math.min(MAX_ADD_MINUTES, state.timeDelta + STEP_MINUTES);
    updateTimeStepperUI();
  });

  els.timePresets.addEventListener('click', (e) => {
    const btn = e.target.closest('.preset-btn');
    if (!btn) return;
    state.timeDelta = Number(btn.dataset.min);
    updateTimeStepperUI();
  });

  els.btnTimeApply.addEventListener('click', () => {
    if (state.selectedWorkNo != null && state.timeDelta !== 0) {
      runAddTime(state.selectedWorkNo, state.timeDelta, { allowUndo: true });
    }
  });

  els.btnTimeQuit.addEventListener('click', () => {
    if (state.selectedWorkNo != null) openQuitSheet(state.selectedWorkNo);
  });

  els.btnCopyNick.addEventListener('click', () => {
    const nick = els.btnCopyNick.dataset.nick || '';
    if (!nick) return;
    const done = () => showToast(`닉네임 복사됨: ${nick}`);
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(nick).then(done).catch(() => showToast('복사 실패', { type: 'error' }));
    }
  });

  // Quit confirm
  els.btnQuitConfirm.addEventListener('click', () => {
    if (state.selectedWorkNo != null) runQuit(state.selectedWorkNo);
  });

  // Settings
  els.settingFavProduct.addEventListener('change', () => {
    state.prefs = savePrefs({ favoriteProductSeq: Number(els.settingFavProduct.value) || null });
    renderBays();
  });

  els.settingQuickAdd.addEventListener('change', () => {
    state.prefs = savePrefs({ quickAddMinutes: Number(els.settingQuickAdd.value) || 15 });
    renderBays();
  });

  els.settingInstantAssign.addEventListener('change', () => {
    state.prefs = savePrefs({ instantAssign: els.settingInstantAssign.checked });
  });

  els.alertStack.addEventListener('click', (e) => {
    const addBtn = e.target.closest('[data-alert-add]');
    if (addBtn) {
      const workNo = Number(addBtn.dataset.alertAdd);
      const key = addBtn.dataset.alertDismiss;
      state.activeAlerts.delete(key);
      renderAlertStack();
      runAddTime(workNo, Number(state.prefs.quickAddMinutes) || 15, { allowUndo: true });
      return;
    }
    const dis = e.target.closest('[data-alert-dismiss]');
    if (dis) {
      state.activeAlerts.delete(dis.dataset.alertDismiss);
      renderAlertStack();
      return;
    }
    const open = e.target.closest('[data-act="open-time"]');
    if (open) openTimeSheet(Number(open.dataset.work));
  });

  els.settingSort.addEventListener('change', () => {
    const [field, type] = els.settingSort.value.split('-').map(Number);
    state.prefs = savePrefs({ orderField: field, orderType: type });
    refreshMachines({ manual: true });
  });

  els.settingAlertPreset.addEventListener('change', () => {
    state.prefs = savePrefs({ alertPreset: els.settingAlertPreset.value });
    checkInAppAlerts();
  });

  els.settingAlertSound.addEventListener('change', () => {
    state.prefs = savePrefs({ alertSound: els.settingAlertSound.checked });
    if (state.prefs.alertSound) playAlertChime();
  });

  const saveWorkerUrl = () => {
    const clean = els.settingWorkerUrl.value.trim().replace(/\/+$/, '');
    state.prefs = savePrefs({ workerUrl: clean });
    syncWorkerShortcutUI();
  };
  els.settingWorkerUrl.addEventListener('change', saveWorkerUrl);
  els.settingWorkerUrl.addEventListener('input', saveWorkerUrl);

  els.linkWorkerShortcut.addEventListener('click', (e) => {
    if (!state.prefs.workerUrl) {
      e.preventDefault();
      els.settingWorkerUrl.scrollIntoView({ behavior: 'smooth', block: 'center' });
      els.settingWorkerUrl.focus();
      showToast('아래에 워커 서버 주소를 먼저 입력해 주세요.');
    }
  });

  els.settingWorkerToken.addEventListener('change', () => {
    state.prefs = savePrefs({ workerToken: els.settingWorkerToken.value.trim() });
  });

  els.settingVapidKey.addEventListener('change', () => {
    state.prefs = savePrefs({ manualVapidKey: els.settingVapidKey.value.trim() });
  });

  els.btnPushSubscribe.addEventListener('click', async () => {
    const baseUrl = els.settingWorkerUrl.value.trim().replace(/\/+$/, '');
    const token = els.settingWorkerToken.value.trim();
    if (!baseUrl) {
      showToast('워커 서버 주소를 먼저 입력해 주세요.', { type: 'error' });
      return;
    }
    if (window.location.protocol === 'https:' && baseUrl.startsWith('http://')) {
      showToast('HTTPS 페이지에서는 http:// 워커로 직접 연결할 수 없습니다. 아래 수동 등록을 사용해 주세요.', {
        type: 'error',
        duration: 4200,
      });
      return;
    }
    state.prefs = savePrefs({ workerUrl: baseUrl, workerToken: token });
    els.btnPushSubscribe.disabled = true;
    els.btnPushSubscribe.textContent = '등록 중...';
    try {
      const headers = { 'Content-Type': 'application/json' };
      if (token) headers['X-Admin-Token'] = token;
      const keyRes = await fetch(`${baseUrl}/api/vapid-public-key`, { headers });
      const keyJson = await keyRes.json().catch(() => ({}));
      if (!keyRes.ok || !keyJson.publicKey) {
        throw new Error(keyJson.error || `워커 연결 실패 (HTTP ${keyRes.status})`);
      }
      const subJson = await createPushSubscription(keyJson.publicKey);
      const subRes = await fetch(`${baseUrl}/api/subscribe`, {
        method: 'POST',
        headers,
        body: JSON.stringify(subJson),
      });
      const subData = await subRes.json().catch(() => ({}));
      if (!subRes.ok) throw new Error(subData.error || '구독 등록 실패');
      els.pushStatus.textContent = `등록 완료 (총 ${subData.subscriptionsCount || 1}대)`;
      showToast('이 기기가 푸시 알림에 등록되었습니다.');
    } catch (err) {
      showToast(err.message || '푸시 등록 실패', { type: 'error' });
    } finally {
      els.btnPushSubscribe.disabled = false;
      els.btnPushSubscribe.textContent = '이 기기 푸시 등록';
    }
  });

  els.btnPushManual.addEventListener('click', async () => {
    const vapidKey = els.settingVapidKey.value.trim();
    if (!vapidKey) {
      showToast('VAPID 공개키를 먼저 붙여넣어 주세요.', { type: 'error' });
      return;
    }
    state.prefs = savePrefs({ manualVapidKey: vapidKey });
    els.btnPushManual.disabled = true;
    els.btnPushManual.textContent = '생성 중...';
    try {
      const subJson = await createPushSubscription(vapidKey);
      const text = JSON.stringify(subJson);
      els.manualSubOutput.value = text;
      els.manualSubWrap.classList.remove('hidden');
      try {
        await navigator.clipboard.writeText(text);
        els.pushStatus.textContent = '구독 JSON이 생성·복사됨';
        showToast('복사 완료! 워커 UI에 붙여넣으세요.');
      } catch {
        // iOS Safari expires user gesture after async subscribe; let user tap the copy button
        els.pushStatus.textContent = '생성 완료 · 아래 복사 버튼을 눌러주세요';
        showToast('생성 완료! 아래 「2. 생성된 JSON 복사」를 눌러주세요.', { duration: 4000 });
      }
    } catch (err) {
      showToast(err.message || '구독 생성 실패', { type: 'error', duration: 4500 });
    } finally {
      els.btnPushManual.disabled = false;
      els.btnPushManual.textContent = '1. 구독 JSON 생성';
    }
  });

  els.btnCopySub.addEventListener('click', () => {
    const text = els.manualSubOutput.value;
    if (!text) return;
    const onCopied = () => {
      els.pushStatus.textContent = '구독 JSON이 복사됨';
      showToast('복사 완료! 워커 UI에 붙여넣으세요.');
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(onCopied).catch(() => {
        els.manualSubOutput.focus();
        els.manualSubOutput.select();
        document.execCommand('copy');
        onCopied();
      });
    } else {
      els.manualSubOutput.focus();
      els.manualSubOutput.select();
      document.execCommand('copy');
      onCopied();
    }
  });

  els.btnLogout.addEventListener('click', async () => {
    await logout();
    showLoginView();
    showToast('로그아웃되었습니다.');
  });

  // Close sheet
  els.backdrop.addEventListener('click', closeSheet);
  for (const btn of document.querySelectorAll('[data-close-sheet]')) {
    btn.addEventListener('click', closeSheet);
  }

  // Toast undo
  els.toastAction.addEventListener('click', () => {
    const fn = state.toastUndoFn;
    clearTimeout(state.toastTimer);
    els.toast.classList.add('hidden');
    state.toastUndoFn = null;
    if (typeof fn === 'function') fn();
  });

  // Resume refresh when returning to app
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden && state.auth) {
      refreshMachines();
      extendSession();
    }
  });
}

function registerServiceWorker() {
  if ('serviceWorker' in navigator && window.location.protocol.startsWith('http')) {
    const hadController = Boolean(navigator.serviceWorker.controller);
    let reloaded = false;
    navigator.serviceWorker.addEventListener('controllerchange', () => {
      if (hadController && !reloaded) {
        reloaded = true;
        window.location.reload();
      }
    });
    navigator.serviceWorker.register('./sw.js', { updateViaCache: 'none' }).catch(() => {});
  }
}

function init() {
  applyTheme(state.prefs.theme || 'dark');
  bindEvents();
  registerServiceWorker();
  const existingAuth = loadAuth();
  if (existingAuth && existingAuth.accessToken && existingAuth.rgnNo) {
    showMainView(existingAuth);
  } else {
    showLoginView();
  }
}

init();
