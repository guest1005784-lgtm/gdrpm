const BASE_URL = 'https://lounge.golfzon.com/v1/gdr-gm';
const CLIENT_TYPE = 'CLI_GM';
const CALL_SOURCE = 'WEB_GM';
const REQUEST_TIMEOUT_MS = 10000;
const REFRESH_BUFFER_MS = 60 * 1000;

const STORAGE_KEYS = {
  auth: 'gdrpm_auth_v1',
  prefs: 'gdrpm_prefs_v1',
};

const BUSINESS_ERROR_MESSAGES = {
  ALREADY_ASSIGNED_MACHINE: '이미 배정된 타석입니다.',
  CANNOT_CHANGE_TIME_TIMES_UP: '이용 시간이 종료되어 시간을 조정할 수 없습니다.',
  ALREADY_USER_LOGOUT: '이미 종료(로그아웃)된 타석입니다.',
};

export class ApiError extends Error {
  constructor(message, { status = 0, code = '', resultCode = null, authExpired = false } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.resultCode = resultCode;
    this.authExpired = authExpired;
  }
}

let onAuthExpiredCallback = null;
let refreshPromise = null;

export function setAuthExpiredHandler(fn) {
  onAuthExpiredCallback = fn;
}

export function loadAuth() {
  try {
    const raw = localStorage.getItem(STORAGE_KEYS.auth);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || !parsed.accessToken) return null;
    return parsed;
  } catch {
    return null;
  }
}

export function saveAuth(auth) {
  localStorage.setItem(STORAGE_KEYS.auth, JSON.stringify(auth));
}

export function clearAuth() {
  localStorage.removeItem(STORAGE_KEYS.auth);
}

export function loadPrefs() {
  const defaults = {
    savedUserId: '',
    rememberId: true,
    favoriteProductSeq: null,
    instantAssign: true,
    quickAddMinutes: 15,
    orderField: 1, // 1: 타석번호, 2: 남은시간
    orderType: 1,  // 1: 오름차순, 2: 내림차순
    columns: 2,    // 2열 또는 1열
    theme: 'dark', // 'dark' 또는 'light'
    alertPreset: '10', // 'off', '10', '5', '10,3'
    alertSound: true,
    workerUrl: '',
    workerToken: '',
    manualVapidKey: '',
  };
  try {
    const raw = localStorage.getItem(STORAGE_KEYS.prefs);
    if (!raw) return defaults;
    return { ...defaults, ...JSON.parse(raw) };
  } catch {
    return defaults;
  }
}

export function savePrefs(partial) {
  const next = { ...loadPrefs(), ...partial };
  localStorage.setItem(STORAGE_KEYS.prefs, JSON.stringify(next));
  return next;
}

async function fetchWithTimeout(url, options) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } catch (err) {
    if (err && err.name === 'AbortError') {
      throw new ApiError('서버 응답 시간이 초과되었습니다. 네트워크를 확인해 주세요.', {
        code: 'TIMEOUT',
      });
    }
    throw new ApiError('네트워크 연결에 실패했습니다. 잠시 후 다시 시도해 주세요.', {
      code: 'NETWORK_ERROR',
    });
  } finally {
    clearTimeout(timer);
  }
}

function buildUrl(path, params) {
  const url = new URL(`${BASE_URL}${path}`);
  if (params) {
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null) {
        url.searchParams.set(key, String(value));
      }
    }
  }
  return url.toString();
}

function triggerAuthExpired(message = '세션이 만료되었습니다. 다시 로그인해 주세요.') {
  clearAuth();
  if (typeof onAuthExpiredCallback === 'function') {
    onAuthExpiredCallback(message);
  }
}

export async function refreshAccessToken() {
  if (refreshPromise) return refreshPromise;

  refreshPromise = (async () => {
    const auth = loadAuth();
    if (!auth || !auth.refreshToken) {
      throw new ApiError('갱신할 로그인 정보가 없습니다.', { status: 401, authExpired: true });
    }

    const res = await fetchWithTimeout(buildUrl('/oauth/member/token/refresh'), {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify({
        refreshToken: auth.refreshToken,
        clientType: CLIENT_TYPE,
        callSource: CALL_SOURCE,
      }),
    });

    let data = null;
    try {
      data = await res.json();
    } catch {
      data = null;
    }

    if (!res.ok || !data || !data.entity || !data.entity.access_token) {
      throw new ApiError(data?.message || '세션이 만료되었습니다. 다시 로그인해 주세요.', {
        status: res.status,
        code: String(data?.code || ''),
        authExpired: true,
      });
    }

    const { access_token, expires_in, refresh_token } = data.entity;
    const expiresInSec = Number(expires_in) || 86399;
    const updated = {
      ...auth,
      accessToken: access_token,
      refreshToken: refresh_token || auth.refreshToken,
      expiresAt: Date.now() + expiresInSec * 1000,
    };
    saveAuth(updated);
    return updated;
  })();

  try {
    return await refreshPromise;
  } finally {
    refreshPromise = null;
  }
}

async function request(path, { method = 'GET', params = null, body = undefined, extraHeaders = {}, skipAuth = false, _retry = false } = {}) {
  let auth = skipAuth ? null : loadAuth();

  if (!skipAuth && auth && path !== '/oauth/member/token/refresh') {
    if (auth.expiresAt && auth.expiresAt - Date.now() < REFRESH_BUFFER_MS && auth.refreshToken) {
      try {
        auth = await refreshAccessToken();
      } catch (err) {
        triggerAuthExpired(err.message);
        throw err;
      }
    }
  }

  const headers = {
    'Content-Type': 'application/json',
    Accept: 'application/json',
    ...extraHeaders,
  };

  if (!skipAuth && auth && auth.accessToken && path !== '/oauth/member/token/refresh') {
    // GDR Manager API expects raw JWT without "Bearer " prefix
    headers.Authorization = auth.accessToken;
    headers.ClientType = CLIENT_TYPE;
    headers.RGNNO = String(auth.rgnNo || 0);
  }

  const res = await fetchWithTimeout(buildUrl(path, params), {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });

  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }

  if (res.status === 401 && !skipAuth) {
    const code = String(data?.code || '');
    if (code === 'ERR2001' || code === 'ERR0010') {
      throw new ApiError(data?.message || '인증 오류가 발생했습니다.', { status: 401, code });
    }
    if (code === '9999') {
      const msg = '직원 정보가 유효하지 않습니다. 다시 로그인해 주세요.';
      triggerAuthExpired(msg);
      throw new ApiError(msg, { status: 401, code, authExpired: true });
    }
    if (
      code === 'ERR0016' ||
      code === 'NOT_FOUND' ||
      String(data?.message || '').toLowerCase().includes('session') ||
      _retry ||
      !auth?.refreshToken
    ) {
      const msg = data?.message || '세션이 만료되었습니다. 다시 로그인해 주세요.';
      triggerAuthExpired(msg);
      throw new ApiError(msg, { status: 401, code, authExpired: true });
    }

    try {
      await refreshAccessToken();
      return await request(path, { method, params, body, extraHeaders, skipAuth, _retry: true });
    } catch (err) {
      triggerAuthExpired(err.message || '세션이 만료되었습니다. 다시 로그인해 주세요.');
      throw err;
    }
  }

  if (!res.ok) {
    throw new ApiError(data?.message || data?.entity?.message || `요청 실패 (HTTP ${res.status})`, {
      status: res.status,
      code: String(data?.code || ''),
    });
  }

  return data;
}

export async function login(userId, password) {
  const res = await fetchWithTimeout(buildUrl('/login'), {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
    },
    body: JSON.stringify({
      callSource: CALL_SOURCE,
      clientType: CLIENT_TYPE,
      userId: userId.trim(),
      password,
    }),
  });

  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }

  if (!res.ok || !data) {
    throw new ApiError(data?.message || data?.entity?.message || '로그인에 실패했습니다.', {
      status: res.status,
    });
  }

  const entity = data.entity || {};

  if (entity.otpAuthYn === 'Y' || entity.otpAuthYn === true) {
    return {
      otpRequired: true,
      otpAuthKey: entity.otpAuthKey,
      otpMaskedPhone: entity.otpMaskedPhone,
      otpExpiresIn: entity.otpExpiresIn,
      userId: userId.trim(),
    };
  }

  const token = entity.token;
  if (entity.result !== 'SUCCESS' || !token || !token.access_token) {
    throw new ApiError(
      entity.message || token?.message || data.message || '아이디 또는 비밀번호를 확인해 주세요.',
      { status: res.status, code: String(data.code || '') }
    );
  }

  return completeLogin(token, userId.trim());
}

export async function verifyOtp({ userId, otpAuthKey, otpCode }) {
  const res = await fetchWithTimeout(buildUrl('/login/otp/verify'), {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
    },
    body: JSON.stringify({
      callSource: CALL_SOURCE,
      clientType: CLIENT_TYPE,
      userId,
      otpAuthKey,
      otpCode: otpCode.trim(),
    }),
  });

  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }

  const entity = data?.entity && typeof data.entity === 'object' ? data.entity : {};
  const token = entity.token || (entity.access_token ? entity : null);
  if (!res.ok || !token || !token.access_token) {
    throw new ApiError(entity.message || data?.message || '인증번호를 확인해 주세요.', {
      status: res.status,
    });
  }

  return completeLogin(token, userId);
}

export async function resendOtp({ userId, otpAuthKey }) {
  const data = await request('/login/otp/resend', {
    method: 'POST',
    skipAuth: true,
    body: { callSource: CALL_SOURCE, clientType: CLIENT_TYPE, userId, otpAuthKey },
  });
  return data?.entity || {};
}

async function completeLogin(token, fallbackUserId) {
  const expiresInSec = Number(token.expires_in) || 86399;
  const initialAuth = {
    accessToken: token.access_token,
    refreshToken: token.refresh_token || '',
    expiresAt: Date.now() + expiresInSec * 1000,
    rgnNo: 0,
    rgnName: '',
    userId: fallbackUserId,
    userName: '',
    managerTypeName: '',
  };
  saveAuth(initialAuth);

  try {
    const afterRes = await request('/employee/login/after', {
      method: 'POST',
      body: null,
      extraHeaders: { GM_LOGGING: 'true' },
    });
    const info = afterRes?.entity || {};
    if (!info.rgnNo) {
      throw new ApiError('매장 정보를 불러오지 못했습니다.');
    }
    const fullAuth = {
      ...initialAuth,
      rgnNo: Number(info.rgnNo),
      rgnName: info.rgnName || 'GDR 매장',
      userId: info.userId || fallbackUserId,
      userName: info.userName || info.userNickName || '',
      managerTypeName: info.managerTypeName || '',
    };
    saveAuth(fullAuth);
    return { otpRequired: false, auth: fullAuth };
  } catch (err) {
    clearAuth();
    throw err;
  }
}

export async function logout() {
  const auth = loadAuth();
  try {
    if (auth?.accessToken) {
      await request('/employee/logout', {
        method: 'POST',
        body: null,
        extraHeaders: { GM_LOGGING: 'true' },
      });
    }
  } catch {
    // Best-effort server logout
  } finally {
    clearAuth();
  }
}

export async function extendSession() {
  const auth = loadAuth();
  if (!auth?.accessToken) return null;
  try {
    return await request('/login/session/extend', {
      method: 'POST',
      body: null,
    });
  } catch {
    return null;
  }
}

export async function getMachines(orderField = 1, orderType = 1) {
  const auth = loadAuth();
  if (!auth?.rgnNo) {
    throw new ApiError('로그인이 필요합니다.', { status: 401, authExpired: true });
  }
  const data = await request('/machine/list', {
    method: 'GET',
    params: { rgnNo: auth.rgnNo, orderField, orderType },
  });
  return Array.isArray(data?.entity) ? data.entity : [];
}

export async function getProducts() {
  const auth = loadAuth();
  if (!auth?.rgnNo) {
    throw new ApiError('로그인이 필요합니다.', { status: 401, authExpired: true });
  }
  const data = await request('/product/shop/list', {
    method: 'GET',
    params: { rgnNo: auth.rgnNo },
  });
  const list = Array.isArray(data?.entity) ? data.entity : [];
  return list.filter((item) => String(item.activeYn || '').toLowerCase() === 'y');
}

function assertControlSuccess(data, fallbackMsg) {
  if (String(data?.code) !== '1') {
    throw new ApiError(data?.message || fallbackMsg, { code: String(data?.code || '') });
  }
  const entity = data?.entity && typeof data.entity === 'object' ? data.entity : {};
  if (entity.resultCode !== 0 && entity.resultCode !== undefined && entity.resultCode !== null) {
    const reasonKey = String(entity.resultMessage || entity.result || entity.message || '');
    const friendly =
      BUSINESS_ERROR_MESSAGES[reasonKey] ||
      BUSINESS_ERROR_MESSAGES[String(entity.errorCode || '')] ||
      entity.message ||
      data?.message ||
      fallbackMsg;
    throw new ApiError(friendly, {
      code: String(data?.code || ''),
      resultCode: entity.resultCode,
    });
  }
  return entity;
}

export async function assignMachine(workNo, shopProductDetailSeq) {
  const auth = loadAuth();
  const data = await request('/machine/assign', {
    method: 'POST',
    params: { rgnNo: auth.rgnNo, workNo, shopProductDetailSeq },
    body: null,
  });
  return assertControlSuccess(data, '타석 배정에 실패했습니다.');
}

export async function addTime(workNo, assignId, addMinutes) {
  const minutes = Number(addMinutes);
  if (!Number.isInteger(minutes) || minutes === 0 || minutes < -20 || minutes > 60 || minutes % 5 !== 0) {
    throw new ApiError('시간 조정은 -20분 ~ +60분 사이 5분 단위로만 가능합니다.');
  }
  const auth = loadAuth();
  const data = await request('/machine/addTime', {
    method: 'POST',
    params: { rgnNo: auth.rgnNo, workNo, assignId, addTime: minutes },
    body: null,
  });
  return assertControlSuccess(data, '시간 조정에 실패했습니다.');
}

export async function quitMachine(workNo, assignId, assignStatus) {
  const auth = loadAuth();
  const endpoint = Number(assignStatus) === 1 ? '/machine/quitOnWait' : '/machine/quit';
  const data = await request(endpoint, {
    method: 'POST',
    params: { rgnNo: auth.rgnNo, workNo, assignId },
    body: null,
  });
  return assertControlSuccess(data, '연습 종료에 실패했습니다.');
}
