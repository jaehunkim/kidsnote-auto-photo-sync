#!/usr/bin/env bash
# 리눅스 서버 초기 설치 스크립트 (Ubuntu / Debian 기준)
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${PROJECT_DIR}"

echo "=== [1/4] Python 가상환경(.venv) 생성 ==="
if ! command -v python3 >/dev/null 2>&1; then
  echo "python3가 설치되어 있지 않습니다. 먼저 python3와 python3-venv를 설치해주세요."
  exit 1
fi

python3 -m venv .venv
source .venv/bin/activate

echo "=== [2/4] Python 패키지 설치 ==="
pip install --upgrade pip
pip install -r requirements.txt

echo "=== [3/4] 기본 폴더 및 .env 준비 ==="
mkdir -p ref_faces data logs output/son output/review

if [ ! -f .env ]; then
  cp .env.example .env
  echo ".env 파일이 생성되었습니다."
fi

chmod +x scripts/run_linux_cron.sh

echo "=== [4/4] 설치 검증 ==="
python -c "import onnxruntime, cv2, insightface, google.oauth2.credentials; print('설치 OK! ONNX:', onnxruntime.__version__, 'InsightFace:', insightface.__version__)"

echo ""
echo "설치가 완료되었습니다! 다음 순서로 진행하세요:"
echo "1) ${PROJECT_DIR}/ref_faces/ 에 아드님 얼굴 사진 5~15장 넣기"
echo "2) ${PROJECT_DIR}/data/gphotos_credentials.json 에 Google OAuth JSON 저장"
echo "3) nano ${PROJECT_DIR}/.env 로 키즈노트 로그인 정보 입력"
echo "4) .venv/bin/python main.py --auth-gphotos  (최초 1회 구글 포토 인증)"
echo "5) .venv/bin/python main.py --dry-run       (인식 테스트)"
