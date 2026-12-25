<p align="center">
  <img src="assets/logo.png" alt="KidsNote Auto Photo Sync Logo" width="180" />
</p>

<h1 align="center">KidsNote Auto Photo Sync</h1>

<p align="center">
  키즈노트(KidsNote) 앨범·알림장에서 내 아이 사진만 자동으로 골라 Google Photos 앨범에 백업하는 자동화 도구
</p>

<p align="center">
  <strong>한국어</strong> | <a href="README.en.md">English</a>
</p>

---

- **아이 사진 5~10장**만 `ref_faces/` 폴더에 넣어두면 바로 시작할 수 있습니다.
- **100% 로컬·무료 얼굴 인식** (`InsightFace buffalo_l` Centroid)으로 동작하며, **Gemini Vision 2차 판별은 선택 사항** (Optional)입니다.
- **닮은 친구 제외 마킹** (`neg_faces/`), **SQLite 중복 방지**, **과거 날짜 백필** (`--since`), **리눅스 `cron` / Windows WSL2 작업 스케줄러 / 안드로이드 Termux**를 모두 지원합니다.

> [!NOTE]
> **책임 있는 사용 및 최소 트래픽 설계 안내**
> - 이 도구는 **본인 계정의 개인 사진 백업 용도**로만 제작되었으며, 키즈노트 서버에 과도한 트래픽을 유발하는 대량·병렬 크롤링을 수행하지 않습니다.
> - SQLite 상태 DB (`state.db`)로 이미 확인한 게시물을 기록하고, **이미 처리한 게시물에 도달하는 즉시 API 조회를 중단**합니다.
> - 권장 주기(하루 1회) 기준 평소 실행 시 API 요청은 **목록 조회 1~2회 + 당일 신규 사진 순차 다운로드** 수준으로, 학부모가 웹 브라우저에서 앨범을 한 번 확인하고 저장하는 트래픽과 사실상 동일합니다.

---

## 동작 파이프라인

1. **키즈노트 수집** (`kidsnote_client.py`): 일반 계정 (`POST /api/web/login/`) 또는 소셜 로그인 (`KIDSNOTE_COOKIE`)으로 앨범·알림장 원본 사진 조회
2. **1차 로컬 얼굴 인식** (`face_matcher.py`): `ref_faces/` (5~10장)의 정규화 중심 벡터(Centroid)로 코사인 유사도 계산 (`neg_faces/` 등록 얼굴 자동 제외)
   - `>= 0.65` (`FACE_THRESHOLD`): 즉시 매칭 → 저장 및 업로드 (API 비용 0원)
   - `< 0.55` (`REVIEW_THRESHOLD`): 즉시 제외 (API 비용 0원)
   - `0.55 ~ 0.65` (경계선): 아래 중 선택
     - **기본 (Gemini 미사용)**: `review/` 폴더에 보관하여 직접 확인
     - **선택 (Gemini 사용 시)**: `GEMINI_API_KEY`가 설정되어 있으면 경계선 사진만 `gemini-3.5-flash`로 2차 판별 후 자동 업로드 또는 제외
3. **Google Photos 자동 업로드** (`google_photos.py`): `photoslibrary.appendonly` 스코프로 지정 앨범에 배치 업로드 (최대 50장 단위, 실패 시 다음 실행에서 자동 재시도)

---

## 빠른 시작 (Linux / WSL2)

### 1. 설치
```bash
git clone https://github.com/jaehunkim/kidsnote-auto-photo-sync.git
cd kidsnote-auto-photo-sync
chmod +x scripts/setup_linux.sh
bash scripts/setup_linux.sh
```
> Ubuntu/Debian에서 `venv`나 OpenCV 기본 라이브러리가 없다면 먼저 설치하세요:
> `sudo apt update && sudo apt install -y python3-venv python3-dev build-essential libgl1 libglib2.0-0`

### 2. 아이 기준 사진 5~10장 넣기
- `ref_faces/` 폴더에 아이 얼굴이 잘 나온 사진 **5~10장** (정면, 측면, 웃는 얼굴 등 다양한 각도)을 넣습니다.
- *(선택)* 자꾸 오탐되는 닮은 친구가 있다면 그 친구 사진을 `neg_faces/` 폴더에 넣어두면 자동 제외됩니다.

### 3. `.env` 설정
```bash
cp .env.example .env
nano .env
```
- **필수**: `KIDSNOTE_USERNAME` / `KIDSNOTE_PASSWORD` (카카오 등 소셜 로그인 계정은 브라우저에서 복사한 `KIDSNOTE_COOKIE` 입력)
- **선택 (Optional)**: 경계선 (`0.55~0.65`) 2차 비전 판별을 쓰고 싶다면 [Google AI Studio](https://aistudio.google.com/apikey)에서 무료 키를 발급받아 `GEMINI_API_KEY=` 입력 (비워두면 로컬 InsightFace만으로 100% 무료 동작)

### 4. Google Photos API 최초 1회 인증
1. [Google Cloud Console](https://console.cloud.google.com/)에서 프로젝트 생성 → **Photos Library API** 활성화
2. **OAuth 동의 화면**: 사용자 데이터 선택 → 앱 이름/이메일 입력 → 범위에 `photoslibrary.appendonly` 추가 → **테스트 사용자**에 본인 Gmail 추가
3. **OAuth 클라이언트 ID** → **데스크톱 앱** 생성 → JSON 다운로드 후 `data/gphotos_credentials.json`에 저장
4. 1회 인증 실행:
   ```bash
   .venv/bin/python main.py --auth-gphotos
   ```
   *(원격 리눅스 서버라면 `ssh -L 8080:localhost:8080 user@host`로 접속 후 실행, WSL2는 `localhost:8080`이 자동 연결되므로 바로 브라우저에서 열면 됩니다.)*

---

## 테스트 및 실행 명령어

```bash
# 키즈노트 로그인 및 자녀 목록 확인
.venv/bin/python main.py --list-children

# 로컬 사진으로 1차 얼굴 인식 점수 테스트
.venv/bin/python main.py --test-face /path/to/photo.jpg

# (선택) 로컬 사진으로 Gemini 2차 판별 테스트
.venv/bin/python main.py --test-gemini /path/to/borderline.jpg

# 저장/업로드 없이 테스트 스캔 (Dry-run)
.venv/bin/python main.py --dry-run

# 실제 동기화 실행
.venv/bin/python main.py

# 특정 날짜까지 과거 앨범 한 번에 백필
MAX_PAGES=20 .venv/bin/python main.py --full-scan --since 2026-12-01
```

---

## 주기적 자동 실행

### 리눅스 서버 (`crontab`)
매일 저녁 8시 자동 실행 예시:
```cron
0 20 * * * /home/<user>/kidsnote-auto-photo-sync/scripts/run_linux_cron.sh
```

### Windows WSL2 (재부팅 후에도 동작하는 Windows 작업 스케줄러 권장)
```powershell
$action = New-ScheduledTaskAction -Execute 'wsl.exe' -Argument '-d Ubuntu-24.04 -- /home/<user>/kidsnote-auto-photo-sync/scripts/run_linux_cron.sh'
$trigger = New-ScheduledTaskTrigger -Daily -At 20:00
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'KidsNoteAutoSync' -Action $action -Trigger $trigger -Settings $settings -Force
```

---

## AI 에이전트 세팅 가이드 (For AI Agents)

이 저장소를 AI 코딩 에이전트에게 넘겨 자동 세팅을 맡길 때의 핵심 체크리스트입니다:
- **필수 사용자 입력 3가지**: ① 아이 기준 사진 5~10장 (`ref_faces/`), ② 키즈노트 로그인 정보 (`.env`), ③ Google OAuth 데스크톱 클라이언트 JSON (`data/gphotos_credentials.json`) + 1회 브라우저 승인 (`--auth-gphotos`)
- **선택 입력**: `GEMINI_API_KEY` (미설정 시 1차 InsightFace만으로 정상 동작, 경계선 사진은 `REVIEW_DIR`에 저장)
- **검증 순서**: `bash scripts/setup_linux.sh` → `--list-children` → `--dry-run` → `main.py` → 스케줄러 등록
- **주의사항**: `.env`, `ref_faces/`, `neg_faces/`, `review/`, `data/`, `output/`은 개인정보 보호를 위해 `.gitignore`에 등록되어 있으며 절대 커밋하지 마세요.
