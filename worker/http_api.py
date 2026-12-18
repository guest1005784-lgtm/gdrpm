import json
import os
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from engine import WorkerEngine
from ui_html import UI_HTML


def make_handler(engine: WorkerEngine, admin_token: str):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return  # Keep stdout clean

        def _cors_headers(self):
            origin = self.headers.get("Origin") or "*"
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Admin-Token, Authorization")

        def _send_json(self, status: int, obj: dict):
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self._cors_headers()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _send_html(self, status: int, html: str):
            raw = html.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self):
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                return {}
            if length > 256 * 1024:
                raise ValueError("요청 본문이 너무 큽니다.")
            raw = self.rfile.read(length).decode("utf-8")
            return json.loads(raw) if raw.strip() else {}

        def _check_auth(self) -> bool:
            if not admin_token:
                return True
            hdr = self.headers.get("X-Admin-Token") or ""
            if hdr == admin_token:
                return True
            auth = self.headers.get("Authorization") or ""
            if auth == f"Bearer {admin_token}":
                return True
            self._send_json(401, {"error": "관리자 토큰이 필요합니다."})
            return False

        def do_OPTIONS(self):
            self.send_response(204)
            self._cors_headers()
            self.end_headers()

        def do_GET(self):
            path = urllib.parse.urlsplit(self.path).path
            if path in ("/", "/index.html"):
                self._send_html(200, UI_HTML)
                return
            if path == "/api/health":
                st = engine.get_status()
                self._send_json(200, {"ok": True, "nowKst": st["nowKst"], "loggedIn": st["loggedIn"], "rgnName": st["rgnName"]})
                return
            if not self._check_auth():
                return
            if path == "/api/status":
                self._send_json(200, engine.get_status())
                return
            if path == "/api/vapid-public-key":
                self._send_json(200, {"publicKey": engine.vapid["publicKey"]})
                return
            self._send_json(404, {"error": "Not found"})

        def do_PUT(self):
            path = urllib.parse.urlsplit(self.path).path
            if not self._check_auth():
                return
            try:
                body = self._read_json()
                if path == "/api/config":
                    updated = engine.update_config(body)
                    self._send_json(200, {"ok": True, "config": updated})
                    return
                self._send_json(404, {"error": "Not found"})
            except Exception as e:
                self._send_json(400, {"error": str(e)})

        def do_POST(self):
            path = urllib.parse.urlsplit(self.path).path
            if not self._check_auth():
                return
            try:
                body = self._read_json()
                if path == "/api/subscribe":
                    cnt = engine.add_subscription(body)
                    self._send_json(200, {"ok": True, "subscriptionsCount": cnt})
                    return
                if path == "/api/unsubscribe":
                    cnt = engine.remove_subscription(body.get("endpoint") or "")
                    self._send_json(200, {"ok": True, "subscriptionsCount": cnt})
                    return
                if path == "/api/test-push":
                    res = engine.broadcast_push("GDR 리모콘 테스트", "Termux 워커에서 푸시 알림이 정상 도착했습니다.", tag="gdrpm-test")
                    self._send_json(200, {"ok": True, **res})
                    return
                if path == "/api/run-alerts":
                    res = engine.check_alerts()
                    self._send_json(200, {"ok": True, **res})
                    return
                if path == "/api/run-scheduler":
                    res = engine.run_scheduler(force=bool(body.get("force")), dry_run=bool(body.get("dryRun")))
                    self._send_json(200, {"ok": True, **res})
                    return
                self._send_json(404, {"error": "Not found"})
            except Exception as e:
                self._send_json(400, {"error": str(e)})

    return Handler


def run_server(engine: WorkerEngine):
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "18790"))
    admin_token = os.environ.get("ADMIN_TOKEN", "").strip()
    server = ThreadingHTTPServer((host, port), make_handler(engine, admin_token))
    engine.log("INFO", f"HTTP 서버 시작: http://{host}:{port} (토큰 인증: {'ON' if admin_token else 'OFF'})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
