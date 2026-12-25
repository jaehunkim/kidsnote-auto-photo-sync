#!/data/data/com.termux/files/usr/bin/bash
# 주기적 실행 래퍼 스크립트 (termux-job-scheduler 또는 cron에서 호출)
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="${PROJECT_DIR}/logs"
LOG_FILE="${LOG_DIR}/sync.log"
mkdir -p "${LOG_DIR}"

# 안드로이드 절전(Doze) 중 추론이 끊기지 않도록 WakeLock 획득
if command -v termux-wake-lock >/dev/null 2>&1; then
  termux-wake-lock || true
  trap 'termux-wake-unlock || true' EXIT
fi

{
  echo "========================================"
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] 키즈노트 자동 동기화 시작"
  cd "${PROJECT_DIR}"
  python3 main.py
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] 작업 종료 (exit=$?)"
} >> "${LOG_FILE}" 2>&1

# 로그 파일이 2,000줄 넘으면 최근 1,000줄만 유지
if [ "$(wc -l < "${LOG_FILE}")" -gt 2000 ]; then
  tail -n 1000 "${LOG_FILE}" > "${LOG_FILE}.tmp" && mv "${LOG_FILE}.tmp" "${LOG_FILE}"
fi
