# 키즈노트 아이 사진 자동 수집 · 하이브리드 얼굴 인식 · Google Photos 자동 업로드

키즈노트(KidsNote) 앨범과 알림장에서 새 사진을 주기적으로 수집하고,
1. **1차 로컬 얼굴 인식** (**InsightFace `buffalo_l`** 정규화 중심 벡터 + `neg_faces` 제외 마킹)으로 고속 필터링하고,
2. **2차 비전 AI 판별** (**Gemini 3.5 Flash**, 선택 사항)으로 측면·배경·모자 등 경계선 사진만 정밀 확인한 뒤,
3. **Google Photos API**로 지정된 구글 포토 앨범에 자동 업로드하는 파이프라인입니다.

리눅스 서버(`cron`), Windows WSL2(**Windows 작업 스케줄러** 연동), 안드로이드 Termux 환경을 모두 지원합니다.

---

## 주요 기능

- **키즈노트 자동 수집**: 일반 계정(`POST /api/web/login/`) 및 소셜 로그인(`KIDSNOTE_COOKIE`) 모두 지원, 커서 기반 페이지네이션 및 `--since YYYY-MM-DD` 과거 백필 지원
- **하이브리드 2단계 얼굴 인식**:
  - `>= 0.65`: 로컬 InsightFace(Centroid)로 즉시 통과 (API 비용 0원)
  - `< 0.55`: 로컬에서 즉시 제외 (API 비용 0원)
  - `0.55 ~ 0.65`: 경계선 사진만 `gemini-3.5-flash`(503/타임아웃 시 `gemini-3.5-flash-lite` 자동 폴백)로 2차 정밀 판별
  - `neg_faces/`: 닮은 친구 사진을 넣어두면 자동으로 제외
- **중복 방지 & 재시도**: SQLite(`data/state.db`)로 이미 처리한 게시물/사진을 기록하며, 업로드 실패 시 다음 실행에서 자동 재시도
- **Google Photos API 직접 업로드**: `photoslibrary.appendonly` 스코프 사용, 지정 이름의 앨범 자동 생성 및 최대 50장 배치 업로드

---

## 1. 설치 (Linux / WSL2)

```bash
git clone <YOUR_REPO_URL> kidsnote_auto
cd kidsnote_auto
chmod +x scripts/setup_linux.sh
bash scripts/setup_linux.sh
```

> Ubuntu/Debian에서 가상환경이나 OpenCV 기본 라이브러리가 없다면 먼저 설치하세요:
> `sudo apt update && sudo apt install -y python3-venv python3-dev build-essential libgl1 libglib2.0-0`

---

## 2. 초기 설정

### 2-1. 기준 사진 등록
- `ref_faces/` 폴더에 아이 얼굴이 잘 나온 사진 **5~15장** 넣기 (정면, 측면, 다양한 표정)
- (선택) 오탐되는 친구가 있으면 `neg_faces/` 폴더에 해당 친구 사진 넣기

### 2-2. `.env` 설정
```bash
cp .env.example .env
nano .env
```
- `KIDSNOTE_USERNAME` / `KIDSNOTE_PASSWORD` (또는 소셜 로그인 시 `KIDSNOTE_COOKIE`) 입력
- (선택) 경계선 2차 판별을 쓰려면 [Google AI Studio](https://aistudio.google.com/apikey)에서 무료 API 키를 발급받아 `GEMINI_API_KEY=` 입력

### 2-3. Google Photos API 최초 1회 인증
1. [Google Cloud Console](https://console.cloud.google.com/)에서 프로젝트 생성 → **`Photos Library API`** 활성화
2. **OAuth 동의 화면**: 사용자 데이터 선택 → 앱 이름/이메일 입력 → 범위에 `photoslibrary.appendonly` 추가 → **테스트 사용자**에 본인 Gmail 추가
3. **OAuth 클라이언트 ID** → **데스크톱 앱** 생성 후 JSON 다운로드 → `data/gphotos_credentials.json`으로 저장
4. 1회 인증 실행 (원격 서버는 `ssh -L 8080:localhost:8080 user@host` 접속 후 실행, WSL2는 포트포워딩 불필요):
   ```bash
   .venv/bin/python main.py --auth-gphotos
   ```

---

## 3. 테스트 및 실행

```bash
# 1) 키즈노트 로그인 및 자녀 목록 확인
.venv/bin/python main.py --list-children

# 2) 로컬 얼굴 인식 점수 테스트
.venv/bin/python main.py --test-face /path/to/sample.jpg

# 3) Gemini 2차 비전 판별 테스트
.venv/bin/python main.py --test-gemini /path/to/borderline.jpg

# 4) 저장/업로드 없이 테스트 스캔 (Dry-run)
.venv/bin/python main.py --dry-run

# 5) 실제 동기화 실행
.venv/bin/python main.py

# 6) 특정 날짜까지 과거 앨범 백필
MAX_PAGES=20 .venv/bin/python main.py --full-scan --since 2026-12-01
```

---

## 4. 주기적 자동 실행

### 방법 A: 리눅스 서버 (`crontab`)
```cron
0 20 * * * /home/<user>/kidsnote_auto/scripts/run_linux_cron.sh
```

### 방법 B: Windows WSL2 (재부팅 후에도 동작하는 Windows 작업 스케줄러 권장)
PowerShell에서 실행:
```powershell
$action = New-ScheduledTaskAction -Execute 'wsl.exe' -Argument '-d Ubuntu-24.04 -- /home/<user>/kidsnote_auto/scripts/run_linux_cron.sh'
$trigger = New-ScheduledTaskTrigger -Daily -At 20:00
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'KidsNoteAutoSync' -Action $action -Trigger $trigger -Settings $settings -Force
```
