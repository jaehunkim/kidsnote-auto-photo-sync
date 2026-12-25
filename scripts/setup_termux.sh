#!/data/data/com.termux/files/usr/bin/bash
# 안드로이드 태블릿 Termux 초기 설치 스크립트
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
echo "=== [1/5] Termux 패키지 업데이트 및 필수 패키지 설치 ==="
pkg update -y
pkg upgrade -y
pkg install -y \
  python \
  python-pip \
  python-onnxruntime \
  opencv-python \
  python-pillow \
  python-numpy \
  clang \
  make \
  libjpeg-turbo \
  termux-api

echo "=== [2/5] 안드로이드 저장소(/sdcard) 접근 권한 요청 ==="
echo "태블릿 화면에 권한 허용 팝업이 뜨면 '허용'을 눌러주세요."
termux-setup-storage || true

echo "=== [3/5] Python 의존성 설치 ==="
pip install --upgrade pip
pip install -r "${PROJECT_DIR}/requirements.txt"

echo "=== [4/5] 기본 폴더 및 .env 준비 ==="
mkdir -p "${PROJECT_DIR}/ref_faces" "${PROJECT_DIR}/data" "${PROJECT_DIR}/logs"
mkdir -p "/sdcard/Pictures/KidsNote_Son" "/sdcard/Pictures/KidsNote_Review" || true

if [ ! -f "${PROJECT_DIR}/.env" ]; then
  cp "${PROJECT_DIR}/.env.example" "${PROJECT_DIR}/.env"
  # Termux 기본 저장 경로로 자동 세팅
  sed -i 's|^OUTPUT_DIR=.*|OUTPUT_DIR=/sdcard/Pictures/KidsNote_Son|' "${PROJECT_DIR}/.env"
  sed -i 's|^REVIEW_DIR=.*|REVIEW_DIR=/sdcard/Pictures/KidsNote_Review|' "${PROJECT_DIR}/.env"
  echo ".env 파일이 생성되었습니다. nano .env 로 로그인 정보를 입력해주세요."
fi

chmod +x "${PROJECT_DIR}/scripts/run_sync.sh"

echo "=== [5/5] 설치 확인 ==="
python3 -c "import onnxruntime, cv2, insightface; print('ONNX:', onnxruntime.__version__, 'CV2:', cv2.__version__, 'InsightFace:', insightface.__version__)"

echo ""
echo "설치가 완료되었습니다!"
echo "1) ${PROJECT_DIR}/ref_faces/ 폴더에 아드님 얼굴 사진 5~15장을 넣어주세요."
echo "2) nano ${PROJECT_DIR}/.env 로 키즈노트 로그인 정보를 입력하세요."
echo "3) python3 ${PROJECT_DIR}/main.py --dry-run 으로 먼저 테스트해보세요."
