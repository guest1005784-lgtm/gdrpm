# GDR 워커 (Termux `.pyz`)

Termux에서 24시간 실행되는 경량 백그라운드 워커입니다. (외부 pip 패키지 없음 — Python 3 표준 라이브러리 + `openssl` + `libcrypto.so.3` 사용)

## 기능
- **종료 임박 알림**: 30초마다 타석 확인 → 설정 시점(기본 10분 전)에 **PWA 웹 푸시(RFC 8291 `aes128gcm` + VAPID ES256)** 발송 (연장 시 자동 리셋)
- **자동 배정 스케줄러**: KST 요일·시간 규칙에 맞춰 **10분 주기**로 `사용전` 타석 자동 배정 (기본값 OFF, 제외 타석·미리보기 지원)
- **내장 모바일 설정 웹 UI**: 기본 포트 `18790` (`ADMIN_TOKEN` 보호)
- **자동 세션 유지**: 20분마다 `/login/session/extend`, 만료 전 `refresh_token` 갱신, 실패 시 자동 재로그인

## 빌드 (맥북)
```bash
bash worker/build.sh
# 결과: ./dist/gdrpm-worker.pyz (코드만 포함)
```

## 배포 (Termux `phone-server`)
```bash
ssh -o BatchMode=yes -o ConnectTimeout=8 phone-server 'mkdir -p ~/gdrpm-worker/data'
scp ./dist/gdrpm-worker.pyz phone-server:~/gdrpm-worker/gdrpm-worker.pyz
```

## 영속 경로 (`~/gdrpm-worker/`)
- `gdrpm-worker.pyz` — 실행 코드만 포함
- `.env` — 계정·포트·`ADMIN_TOKEN` (`chmod 600`)
- `data/config.json` — 알림/스케줄러 설정
- `data/state.json` — 토큰, 푸시 구독 목록, 알림 발송 이력
- `data/vapid.json` — 자동 생성된 VAPID 키쌍 (`chmod 600`)

## 실행
```bash
# 포그라운드 테스트
ssh phone-server 'cd ~/gdrpm-worker && python gdrpm-worker.pyz'

# 백그라운드 실행
ssh phone-server 'cd ~/gdrpm-worker && nohup python gdrpm-worker.pyz > data/worker.log 2>&1 & echo $! > data/worker.pid'
```
