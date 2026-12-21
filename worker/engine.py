import math
import os
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone

from config import load_config, load_state, save_config, save_state
from gdr_api import GdrApiError, GdrClient
from webpush import PushGoneError, load_or_create_vapid, send_web_push

KST = timezone(timedelta(hours=9))
IDLE_STATUSES = {0, 3, 4, 5, 7}


def now_kst() -> datetime:
    return datetime.now(KST)


def fmt_kst(ts: float | None = None) -> str:
    dt = datetime.fromtimestamp(ts, KST) if ts else now_kst()
    return dt.strftime("%H:%M:%S")


def display_nick(nick) -> str:
    if not nick:
        return "게스트"
    return str(nick).strip() or "게스트"


def parse_exp_end_sec(machine: dict) -> int:
    exp = machine.get("expEndDate")
    if exp:
        try:
            iso = str(exp).replace("Z", "+00:00")
            dt = datetime.fromisoformat(iso)
            return max(0, int(dt.timestamp() - time.time()))
        except ValueError:
            pass
    return max(0, int(machine.get("remainMinutes") or 0) * 60)


def _hhmm_to_min(hhmm: str) -> int:
    parts = str(hhmm or "00:00").split(":")
    h = int(parts[0])
    m = int(parts[1]) if len(parts) > 1 else 0
    return h * 60 + m


def matching_schedule_rule(cfg: dict, dt: datetime | None = None):
    dt = dt or now_kst()
    # Python weekday: Mon=0..Sun=6 -> JS/UI convention: Sun=0, Mon=1..Sat=6
    js_day = (dt.weekday() + 1) % 7
    prev_day = (js_day - 1) % 7
    cur_min = dt.hour * 60 + dt.minute

    sched = cfg.get("scheduler") or {}
    for rule in sched.get("rules") or []:
        if not rule.get("enabled"):
            continue
        days = {int(d) for d in (rule.get("days") or [])}
        start_m = _hhmm_to_min(rule.get("start", "00:00"))
        end_m = _hhmm_to_min(rule.get("end", "00:00"))
        if start_m == end_m:
            if js_day in days:
                return rule
        elif start_m < end_m:
            if js_day in days and start_m <= cur_min < end_m:
                return rule
        else:
            # Overnight rule crossing midnight (e.g. 08:00 ~ 02:00)
            if (js_day in days and cur_min >= start_m) or (prev_day in days and cur_min < end_m):
                return rule
    return None


class WorkerEngine:
    def __init__(self):
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self.logs = deque(maxlen=120)
        self.config = load_config()
        self.state = load_state()
        self.vapid = load_or_create_vapid()
        self.last_machines = []
        self.last_products = []
        self.last_error = ""
        self._last_extend = 0.0
        self._last_product_fetch = 0.0
        self._last_error_push = 0.0

        self.client = GdrClient(
            user_id=os.environ.get("GDR_USER_ID", ""),
            password=os.environ.get("GDR_PASSWORD", ""),
            auth=self.state.get("auth"),
            on_auth_change=self._on_auth_change,
        )

    def log(self, level: str, message: str):
        entry = {"ts": int(time.time()), "time": fmt_kst(), "level": level, "message": message}
        with self._lock:
            self.logs.appendleft(entry)
        print(f"[{entry['time']}] [{level}] {message}", flush=True)

    def _on_auth_change(self, new_auth):
        with self._lock:
            self.state["auth"] = new_auth
            save_state(self.state)

    def _save_state(self):
        with self._lock:
            save_state(self.state)

    def update_config(self, new_cfg: dict):
        with self._lock:
            self.config = save_config(new_cfg)
        self.log("INFO", "설정이 저장되었습니다.")
        return self.config

    def add_subscription(self, sub: dict):
        endpoint = (sub or {}).get("endpoint")
        keys = (sub or {}).get("keys") or {}
        if not endpoint or not keys.get("p256dh") or not keys.get("auth"):
            raise ValueError("유효하지 않은 푸시 구독 정보입니다.")
        clean = {
            "endpoint": endpoint,
            "keys": {"p256dh": keys["p256dh"], "auth": keys["auth"]},
            "addedAt": int(time.time()),
        }
        with self._lock:
            subs = [s for s in self.state.get("subscriptions", []) if s.get("endpoint") != endpoint]
            subs.append(clean)
            self.state["subscriptions"] = subs
            save_state(self.state)
            count = len(subs)
        self.log("INFO", f"푸시 기기 등록 완료 (총 {count}대)")
        return count

    def remove_subscription(self, endpoint: str):
        with self._lock:
            subs = [s for s in self.state.get("subscriptions", []) if s.get("endpoint") != endpoint]
            self.state["subscriptions"] = subs
            save_state(self.state)
            return len(subs)

    def broadcast_push(self, title: str, body: str, tag: str = "gdrpm", work_no=None):
        with self._lock:
            subs = list(self.state.get("subscriptions") or [])
        if not subs:
            return {"sent": 0, "failed": 0, "removed": 0}

        pwa_url = os.environ.get("PWA_URL", "https://guest1005784-lgtm.github.io/gdrpm/")
        vapid_subject = os.environ.get("VAPID_SUBJECT") or pwa_url
        payload = {"title": title, "body": body, "tag": tag, "url": pwa_url, "workNo": work_no}
        sent = 0
        failed = 0
        removed_endpoints = []

        for sub in subs:
            try:
                send_web_push(sub, payload, self.vapid, subject=vapid_subject)
                sent += 1
            except PushGoneError as e:
                removed_endpoints.append(sub.get("endpoint"))
                self.log("WARN", f"만료된 푸시 구독 제거: {e}")
            except Exception as e:
                failed += 1
                self.log("ERROR", f"푸시 발송 오류: {e}")

        if removed_endpoints:
            with self._lock:
                self.state["subscriptions"] = [
                    s for s in self.state.get("subscriptions", []) if s.get("endpoint") not in removed_endpoints
                ]
                save_state(self.state)

        return {"sent": sent, "failed": failed, "removed": len(removed_endpoints)}

    def _notify_error_if_needed(self, msg: str):
        self.last_error = msg
        self.log("ERROR", msg)
        alerts = self.config.get("alerts") or {}
        if alerts.get("notifyOnError") and time.time() - self._last_error_push > 1800:
            self._last_error_push = time.time()
            self.broadcast_push("GDR 워커 오류", msg, tag="gdrpm-error")

    def refresh_products(self, force=False):
        if not force and self.last_products and time.time() - self._last_product_fetch < 600:
            return self.last_products
        products = self.client.get_products()
        with self._lock:
            self.last_products = products
            self._last_product_fetch = time.time()
        return products

    def _pick_default_product(self, products: list):
        wanted = (self.config.get("scheduler") or {}).get("productSeq")
        if wanted is not None:
            for p in products:
                if int(p.get("shopProductDetailSeq", -1)) == int(wanted):
                    return p
        for p in products:
            if int(p.get("trainingTime") or 0) == 60:
                return p
        return products[0] if products else None

    def check_alerts(self):
        machines = self.client.get_machines()
        with self._lock:
            self.last_machines = machines
            self.last_error = ""
            self.state["lastAlertRun"] = int(time.time())

        self.check_auto_extend(machines)

        alerts_cfg = self.config.get("alerts") or {}
        if not alerts_cfg.get("enabled"):
            self._save_state()
            return {"checked": len(machines), "notified": 0}

        thresholds = sorted({int(m) for m in (alerts_cfg.get("minutes") or [10]) if int(m) > 0}, reverse=True)
        if not thresholds:
            return {"checked": len(machines), "notified": 0}

        sent_map = dict(self.state.get("sentAlerts") or {})
        active_ids = set()
        notified = 0

        for m in machines:
            if not m.get("alive") or int(m.get("assignStatus") or 0) != 2:
                continue
            assign_id = str(m.get("assignId") or "")
            if not assign_id or assign_id == "0":
                continue
            active_ids.add(assign_id)

            remain_sec = parse_exp_end_sec(m)
            remain_min = math.ceil(remain_sec / 60)
            already = set(int(x) for x in sent_map.get(assign_id, []))

            # If extended above a threshold (+1 min hysteresis), allow re-alerting later
            already = {t for t in already if remain_min <= t + 1}

            for t in thresholds:
                if remain_min <= t and remain_sec > 0 and t not in already:
                    already.add(t)
                    bay = m.get("workName") or m.get("intWorkName") or m.get("workNo")
                    nick = display_nick(m.get("userNickName"))
                    title = f"{bay}번 타석 · {remain_min}분 남음"
                    body = f"{nick} 님 이용 중 (탭하여 리모콘 열기)"
                    res = self.broadcast_push(title, body, tag=f"bay-{m.get('workNo')}-{t}", work_no=m.get("workNo"))
                    self.log("ALERT", f"{title} ({nick}) → 푸시 {res['sent']}건")
                    notified += 1
                    break

            sent_map[assign_id] = sorted(already, reverse=True)

        # Prune finished assignIds
        sent_map = {k: v for k, v in sent_map.items() if k in active_ids and v}
        with self._lock:
            self.state["sentAlerts"] = sent_map
            save_state(self.state)

        return {"checked": len(machines), "notified": notified}

    def check_auto_extend(self, machines: list):
        auto_cfg = self.config.get("autoExtend") or {}
        if not auto_cfg.get("enabled"):
            return 0
        raw_list = auto_cfg.get("nicknames") or []
        if not raw_list:
            return 0

        default_target = int(auto_cfg.get("maxTotalMinutes") or 120)
        targets = {}
        for item in raw_list:
            if isinstance(item, str):
                nk = item.strip()
                target_total = default_target
            elif isinstance(item, dict):
                nk = str(item.get("nickname") or "").strip()
                if item.get("targetMinutes"):
                    target_total = int(item["targetMinutes"])
                elif item.get("minutes"):
                    target_total = 60 + int(item["minutes"])
                else:
                    target_total = default_target
            else:
                continue
            if nk:
                target_total = max(65, min(180, (target_total // 5) * 5))
                targets[nk.lower()] = target_total

        if not targets:
            return 0

        now_ts = int(time.time())
        done_map = dict(self.state.get("extendedAssignIds") or {})
        extended_count = 0
        dirty = False

        for m in machines:
            if not m.get("alive") or int(m.get("assignStatus") or 0) != 2:
                continue
            assign_id = str(m.get("assignId") or "")
            if not assign_id or assign_id == "0" or assign_id in done_map:
                continue
            raw_nick = m.get("userNickName")
            if not raw_nick:
                continue
            nick = str(raw_nick).strip()
            target_total = targets.get(nick.lower())
            if not target_total:
                continue

            bay = m.get("workName") or m.get("intWorkName") or m.get("workNo")
            cur_service = int(m.get("serviceTime") or 0)
            needed = ((target_total - cur_service) // 5) * 5
            if needed <= 0:
                done_map[assign_id] = {"nickname": nick, "minutes": 0, "skipped": True, "ts": now_ts}
                dirty = True
                self.log("INFO", f"{bay}번 타석 {nick} 님 이미 {cur_service}분 이용 중 (목표 {target_total}분 도달, 건너뜀)")
                continue

            try:
                added_total = 0
                remaining = needed
                for _ in range(2):
                    if remaining < 5:
                        break
                    chunk = min(60, remaining)
                    self.client.add_time(m["workNo"], m["assignId"], chunk)
                    added_total += chunk
                    remaining -= chunk
                    if remaining >= 5:
                        time.sleep(0.3)

                done_map[assign_id] = {"nickname": nick, "minutes": added_total, "target": target_total, "ts": now_ts}
                dirty = True
                extended_count += 1
                total_after = cur_service + added_total
                self.log("VIP", f"{bay}번 타석 · {nick} +{added_total}분 자동 맞춤 (총 {total_after}분)")
                if auto_cfg.get("notifyOnExtend", True):
                    self.broadcast_push(
                        f"{bay}번 타석 · {nick} +{added_total}분",
                        f"지정 회원 자동 시간 맞춤 완료 (총 {total_after}분)",
                        tag=f"vip-{assign_id}",
                        work_no=m.get("workNo"),
                    )
            except Exception as e:
                self.log("ERROR", f"{bay}번 타석 {nick} 자동 연장 실패: {e}")

        # Prune records older than 24h
        pruned = {k: v for k, v in done_map.items() if now_ts - int((v or {}).get("ts") or 0) < 86400}
        if dirty or len(pruned) != len(done_map):
            with self._lock:
                self.state["extendedAssignIds"] = pruned
                save_state(self.state)

        return extended_count

    def run_scheduler(self, force=False, dry_run=False):
        sched = self.config.get("scheduler") or {}
        if not force and not sched.get("enabled"):
            return {"ran": False, "reason": "disabled"}

        rule = matching_schedule_rule(self.config)
        if not force and not rule:
            return {"ran": False, "reason": "outside_window"}

        machines = self.client.get_machines()
        products = self.refresh_products()
        product = self._pick_default_product(products)
        if not product:
            raise GdrApiError("자동 배정할 활성 상품이 없습니다.")

        excluded = {str(x).strip() for x in (sched.get("excludedBays") or [])}
        targets = []
        for m in machines:
            if not m.get("alive"):
                continue
            st = int(m.get("assignStatus") or 0)
            if st not in IDLE_STATUSES:
                continue
            bay_str = str(m.get("workName") or m.get("intWorkName") or "")
            if bay_str in excluded or str(m.get("workNo")) in excluded:
                continue
            targets.append(m)

        assigned = []
        errors = []
        prod_seq = int(product["shopProductDetailSeq"])
        prod_name = product.get("shopProductName") or "상품"

        for m in targets:
            bay = m.get("workName") or m.get("workNo")
            if dry_run:
                assigned.append(str(bay))
                continue
            try:
                self.client.assign_machine(m["workNo"], prod_seq)
                assigned.append(str(bay))
                self.log("SCHED", f"{bay}번 타석 자동 배정 완료 ({prod_name})")
                time.sleep(0.35)
            except Exception as e:
                errors.append(f"{bay}번: {e}")
                self.log("ERROR", f"{bay}번 타석 자동 배정 실패: {e}")

        if not dry_run:
            with self._lock:
                self.last_machines = machines
                self.state["lastSchedulerRun"] = int(time.time())
                save_state(self.state)

            if assigned and (self.config.get("alerts") or {}).get("notifyOnAssign"):
                bays_txt = ", ".join(f"{b}번" for b in assigned)
                self.broadcast_push(
                    f"타석 자동 배정 ({len(assigned)}건)",
                    f"{bays_txt} → {prod_name}",
                    tag="gdrpm-sched",
                )

        return {
            "ran": True,
            "dryRun": dry_run,
            "rule": rule.get("label") if rule else ("수동" if force else None),
            "product": prod_name,
            "targets": len(targets),
            "assigned": assigned,
            "errors": errors,
        }

    def get_status(self):
        with self._lock:
            auth = self.state.get("auth") or {}
            machines = list(self.last_machines)
            products = list(self.last_products)
            subs_count = len(self.state.get("subscriptions") or [])
            last_sched = self.state.get("lastSchedulerRun") or 0
            last_alert = self.state.get("lastAlertRun") or 0
            logs = list(self.logs)[:40]

        counts = {"total": len(machines), "in_use": 0, "waiting": 0, "idle": 0, "offline": 0}
        bays = []
        for m in machines:
            if not m.get("alive"):
                counts["offline"] += 1
                st_label = "offline"
            else:
                st = int(m.get("assignStatus") or 0)
                if st == 2:
                    counts["in_use"] += 1
                    st_label = "in_use"
                elif st in (1, 6):
                    counts["waiting"] += 1
                    st_label = "waiting"
                else:
                    counts["idle"] += 1
                    st_label = "idle"
            bays.append(
                {
                    "workNo": m.get("workNo"),
                    "workName": str(m.get("workName") or ""),
                    "status": st_label,
                    "userNickName": str(m.get("userNickName")).strip() if m.get("userNickName") else None,
                    "serviceTime": int(m.get("serviceTime") or 0),
                }
            )

        rule = matching_schedule_rule(self.config)
        return {
            "ok": True,
            "nowKst": now_kst().strftime("%Y-%m-%d %H:%M:%S"),
            "loggedIn": bool(auth.get("accessToken") and auth.get("rgnNo")),
            "rgnName": auth.get("rgnName") or "",
            "userId": auth.get("userId") or "",
            "lastError": self.last_error,
            "subscriptionsCount": subs_count,
            "vapidPublicKey": self.vapid["publicKey"],
            "activeRule": rule.get("label") if rule else None,
            "lastSchedulerRun": fmt_kst(last_sched) if last_sched else None,
            "lastAlertRun": fmt_kst(last_alert) if last_alert else None,
            "counts": counts,
            "bays": bays,
            "products": [
                {
                    "shopProductDetailSeq": p.get("shopProductDetailSeq"),
                    "shopProductName": p.get("shopProductName"),
                    "trainingTime": p.get("trainingTime"),
                }
                for p in products
            ],
            "config": self.config,
            "logs": logs,
        }

    def start(self):
        t = threading.Thread(target=self._loop, name="gdrpm-engine", daemon=True)
        t.start()
        return t

    def stop(self):
        self._stop.set()

    def _loop(self):
        self.log("INFO", "GDR 워커 시작")
        while not self._stop.is_set():
            try:
                now = time.time()
                if now - self._last_extend >= 20 * 60:
                    self.client.ensure_auth()
                    self.client.extend_session()
                    self._last_extend = now

                if now - self._last_product_fetch >= 600:
                    self.refresh_products()

                self.check_alerts()

                sched = self.config.get("scheduler") or {}
                interval_sec = max(1, int(sched.get("intervalMinutes") or 10)) * 60
                last_run = self.state.get("lastSchedulerRun") or 0
                if sched.get("enabled") and now - last_run >= interval_sec:
                    self.run_scheduler(force=False, dry_run=False)
            except Exception as e:
                self._notify_error_if_needed(str(e))

            sleep_sec = max(15, int((self.config.get("alerts") or {}).get("checkIntervalSec") or 30))
            self._stop.wait(sleep_sec)
