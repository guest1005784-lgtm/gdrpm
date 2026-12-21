import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://lounge.golfzon.com/v1/gdr-gm"
CLIENT_TYPE = "CLI_GM"
CALL_SOURCE = "WEB_GM"
TIMEOUT_SEC = 10
REFRESH_BUFFER_SEC = 90


class GdrApiError(Exception):
    def __init__(self, message, status=0, code="", auth_expired=False):
        super().__init__(message)
        self.status = status
        self.code = code
        self.auth_expired = auth_expired


class GdrClient:
    def __init__(self, user_id, password, auth=None, on_auth_change=None):
        self.user_id = (user_id or "").strip()
        self.password = password or ""
        self.auth = auth
        self.on_auth_change = on_auth_change
        self._lock = threading.RLock()

    def _set_auth(self, new_auth):
        self.auth = new_auth
        if callable(self.on_auth_change):
            self.on_auth_change(new_auth)

    def _raw_request(self, path, method="GET", params=None, body=None, send_body=False, headers=None):
        url = f"{BASE_URL}{path}"
        if params:
            qs = urllib.parse.urlencode({k: str(v) for k, v in params.items() if v is not None})
            if qs:
                url = f"{url}?{qs}"

        req_headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if headers:
            req_headers.update(headers)

        data_bytes = None
        if send_body:
            data_bytes = json.dumps(body).encode("utf-8")

        req = urllib.request.Request(url, data=data_bytes, headers=req_headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_SEC) as resp:
                status = resp.status
                raw = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            status = e.code
            raw = e.read().decode("utf-8", errors="replace")
        except urllib.error.URLError as e:
            raise GdrApiError(f"네트워크 오류: {e.reason}", code="NETWORK_ERROR")
        except TimeoutError:
            raise GdrApiError("서버 응답 시간 초과", code="TIMEOUT")

        try:
            parsed = json.loads(raw) if raw else None
        except json.JSONDecodeError:
            parsed = None
        return status, parsed

    def login(self):
        with self._lock:
            if not self.user_id or not self.password:
                raise GdrApiError("GDR_USER_ID / GDR_PASSWORD 환경변수가 설정되지 않았습니다.")

            status, data = self._raw_request(
                "/login",
                method="POST",
                send_body=True,
                body={
                    "callSource": CALL_SOURCE,
                    "clientType": CLIENT_TYPE,
                    "userId": self.user_id,
                    "password": self.password,
                },
            )
            if not (200 <= status < 500) or not isinstance(data, dict):
                raise GdrApiError(f"로그인 실패 (HTTP {status})", status=status)

            entity = data.get("entity") or {}
            if entity.get("otpAuthYn") in ("Y", True):
                raise GdrApiError("SMS 2차 인증(OTP)이 활성화되어 있어 무인 로그인할 수 없습니다.", auth_expired=True)

            token = entity.get("token") or {}
            if entity.get("result") != "SUCCESS" or not token.get("access_token"):
                msg = entity.get("message") or token.get("message") or data.get("message") or "로그인 실패"
                raise GdrApiError(msg, status=status, code=str(data.get("code") or ""))

            expires_in = int(token.get("expires_in") or 86399)
            temp_auth = {
                "accessToken": token["access_token"],
                "refreshToken": token.get("refresh_token") or "",
                "expiresAt": int(time.time()) + expires_in,
                "rgnNo": 0,
                "rgnName": "",
                "userId": self.user_id,
            }

            after_status, after_data = self._raw_request(
                "/employee/login/after",
                method="POST",
                send_body=True,
                body=None,
                headers={
                    "Authorization": temp_auth["accessToken"],
                    "ClientType": CLIENT_TYPE,
                    "RGNNO": "0",
                    "GM_LOGGING": "true",
                },
            )
            if after_status != 200 or not isinstance(after_data, dict):
                raise GdrApiError(f"매장 정보 조회 실패 (HTTP {after_status})", status=after_status)

            info = after_data.get("entity") or {}
            if not info.get("rgnNo"):
                raise GdrApiError("매장 번호(rgnNo)를 가져오지 못했습니다.")

            full_auth = {
                **temp_auth,
                "rgnNo": int(info["rgnNo"]),
                "rgnName": info.get("rgnName") or "GDR 매장",
                "userId": info.get("userId") or self.user_id,
            }
            self._set_auth(full_auth)
            return full_auth

    def refresh_token(self):
        with self._lock:
            if not self.auth or not self.auth.get("refreshToken"):
                return self.login()

            status, data = self._raw_request(
                "/oauth/member/token/refresh",
                method="POST",
                send_body=True,
                body={
                    "refreshToken": self.auth["refreshToken"],
                    "clientType": CLIENT_TYPE,
                    "callSource": CALL_SOURCE,
                },
            )
            entity = (data or {}).get("entity") if isinstance(data, dict) else None
            if status != 200 or not isinstance(entity, dict) or not entity.get("access_token"):
                return self.login()

            expires_in = int(entity.get("expires_in") or 86399)
            updated = {
                **self.auth,
                "accessToken": entity["access_token"],
                "refreshToken": entity.get("refresh_token") or self.auth["refreshToken"],
                "expiresAt": int(time.time()) + expires_in,
            }
            self._set_auth(updated)
            return updated

    def ensure_auth(self):
        with self._lock:
            if not self.auth or not self.auth.get("accessToken") or not self.auth.get("rgnNo"):
                return self.login()
            if self.auth.get("expiresAt", 0) - time.time() < REFRESH_BUFFER_SEC:
                return self.refresh_token()
            return self.auth

    def _authed_request(self, path, method="GET", params=None, body=None, send_body=False, retry_stage=0):
        auth = self.ensure_auth()
        status, data = self._raw_request(
            path,
            method=method,
            params=params,
            body=body,
            send_body=send_body,
            headers={
                "Authorization": auth["accessToken"],
                "ClientType": CLIENT_TYPE,
                "RGNNO": str(auth["rgnNo"]),
            },
        )

        if status == 401 and retry_stage < 2:
            code = str((data or {}).get("code") or "") if isinstance(data, dict) else ""
            msg = str((data or {}).get("message") or "") if isinstance(data, dict) else ""
            if code in ("ERR2001", "ERR0010"):
                raise GdrApiError(msg or "인증 오류", status=401, code=code)
            needs_relogin = (
                retry_stage == 1
                or code in ("ERR0016", "9999", "NOT_FOUND")
                or "session" in msg.lower()
            )
            if needs_relogin:
                self.login()
                return self._authed_request(
                    path, method=method, params=params, body=body, send_body=send_body, retry_stage=2
                )
            self.refresh_token()
            return self._authed_request(
                path, method=method, params=params, body=body, send_body=send_body, retry_stage=1
            )

        if status < 200 or status >= 300:
            msg = (data or {}).get("message") if isinstance(data, dict) else None
            raise GdrApiError(msg or f"API 오류 (HTTP {status})", status=status)

        return data or {}

    def extend_session(self):
        if not self.auth:
            return None
        return self._authed_request("/login/session/extend", method="POST", send_body=True, body=None)

    def get_machines(self):
        auth = self.ensure_auth()
        data = self._authed_request(
            "/machine/list",
            method="GET",
            params={"rgnNo": auth["rgnNo"], "orderField": 1, "orderType": 1},
        )
        entity = data.get("entity")
        return entity if isinstance(entity, list) else []

    def get_products(self):
        auth = self.ensure_auth()
        data = self._authed_request(
            "/product/shop/list",
            method="GET",
            params={"rgnNo": auth["rgnNo"]},
        )
        entity = data.get("entity")
        if not isinstance(entity, list):
            return []
        return [p for p in entity if str(p.get("activeYn") or "").lower() == "y"]

    def assign_machine(self, work_no, shop_product_detail_seq):
        auth = self.ensure_auth()
        data = self._authed_request(
            "/machine/assign",
            method="POST",
            params={
                "rgnNo": auth["rgnNo"],
                "workNo": int(work_no),
                "shopProductDetailSeq": int(shop_product_detail_seq),
            },
            send_body=True,
            body=None,
        )
        if str(data.get("code")) != "1":
            raise GdrApiError(data.get("message") or "타석 배정 실패", code=str(data.get("code") or ""))
        entity = data.get("entity") if isinstance(data.get("entity"), dict) else {}
        rc = entity.get("resultCode")
        if rc not in (0, None):
            msg = entity.get("resultMessage") or entity.get("message") or data.get("message") or f"배정 오류({rc})"
            raise GdrApiError(str(msg), code=str(rc))
        return entity

    def add_time(self, work_no, assign_id, add_minutes):
        minutes = int(add_minutes)
        if minutes == 0 or minutes < -20 or minutes > 60 or minutes % 5 != 0:
            raise GdrApiError("시간 조정은 -20분 ~ +60분 사이 5분 단위로만 가능합니다.")
        auth = self.ensure_auth()
        data = self._authed_request(
            "/machine/addTime",
            method="POST",
            params={
                "rgnNo": auth["rgnNo"],
                "workNo": int(work_no),
                "assignId": int(assign_id),
                "addTime": minutes,
            },
            send_body=True,
            body=None,
        )
        if str(data.get("code")) != "1":
            raise GdrApiError(data.get("message") or "시간 조정 실패", code=str(data.get("code") or ""))
        entity = data.get("entity") if isinstance(data.get("entity"), dict) else {}
        rc = entity.get("resultCode")
        if rc not in (0, None):
            msg = entity.get("resultMessage") or entity.get("message") or data.get("message") or f"시간 조정 오류({rc})"
            raise GdrApiError(str(msg), code=str(rc))
        return entity
