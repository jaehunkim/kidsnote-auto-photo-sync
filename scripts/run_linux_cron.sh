#!/usr/bin/env bash
# Linux / WSL2 / macOS(맥미니) 공용 주기적 실행 래퍼 (중복 실행 방지 + 로그 관리)
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="${PROJECT_DIR}/logs"
LOG_FILE="${LOG_DIR}/sync.log"
LOCK_FILE="${PROJECT_DIR}/data/sync.lock"
LOCK_DIR="${PROJECT_DIR}/data/sync.lock.d"
mkdir -p "${LOG_DIR}" "${PROJECT_DIR}/data"

# 중복 실행 방지 (Linux는 flock, macOS는 원자적 mkdir 락 사용)
if command -v flock >/dev/null 2>&1; then
  exec 9>"${LOCK_FILE}"
  if ! flock -n 9; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] 이미 실행 중인 프로세스가 있어 건너뜁니다." >> "${LOG_FILE}"
    exit 0
  fi
else
  if ! mkdir "${LOCK_DIR}" 2>/dev/null; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] 이미 실행 중인 프로세스가 있어 건너뜁니다." >> "${LOG_FILE}"
    exit 0
  fi
  trap 'rmdir "${LOCK_DIR}" 2>/dev/null || true' EXIT
fi

{
  echo "========================================"
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] 키즈노트 자동 동기화 시작"
  cd "${PROJECT_DIR}"
  "${PROJECT_DIR}/.venv/bin/python" main.py
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] 작업 종료 (exit=$?)"
} >> "${LOG_FILE}" 2>&1

# 로그 파일이 2,000줄 넘으면 최근 1,000줄만 유지
if [ "$(wc -l < "${LOG_FILE}")" -gt 2000 ]; then
  tail -n 1000 "${LOG_FILE}" > "${LOG_FILE}.tmp" && mv "${LOG_FILE}.tmp" "${LOG_FILE}"
fi
