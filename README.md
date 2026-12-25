<p align="center">
  <img src="assets/logo.png" alt="KidsNote Auto Photo Sync Logo" width="180" />
</p>

<h1 align="center">KidsNote Auto Photo Sync</h1>

<p align="center">
  키즈노트 앨범 속에서 우리 아이 사진만 쏙 골라 구글 포토에 차곡차곡 모아주는 작은 도구
</p>

<p align="center">
  <strong>한국어</strong> | <a href="README.en.md">English</a>
</p>

---

매일 저녁 키즈노트에 올라오는 수십 장의 사진 속에서 우리 아이 얼굴을 일일이 찾아 저장하는 일이 은근히 번거로워 직접 만들었습니다.

- 아이 얼굴이 잘 나온 사진 **5~10장**만 `ref_faces/` 폴더에 넣어두면 바로 쓸 수 있습니다.
- 내 컴퓨터에서 **무료 로컬 얼굴 인식** (`InsightFace`)으로 돌아가기 때문에 따로 비용이 들지 않습니다.
- 옆모습이나 모자 쓴 사진처럼 살짝 애매한 사진까지 챙기고 싶다면, 선택 사항으로 **Gemini 무료 API**를 붙여 한 번 더 확인하게 할 수도 있습니다.
- 우리 아이와 닮은 친구가 가끔 섞여 들어올 때는 `neg_faces/` 폴더에 그 친구 사진을 넣어두면 다음부터는 알아서 걸러줍니다.

> [!NOTE]
> **키즈노트 서버에 부담 주지 않도록 조심해서 만들었습니다**
> - 본인 계정의 소중한 아이 사진을 개인적으로 백업하기 위한 용도로만 써주세요.
> - 이미 확인한 앨범은 로컬 DB (`state.db`)에 기록해 두고, 어제 본 글이 나오면 그 자리에서 바로 멈춥니다.
> - 하루에 한 번 돌려두면 목록 1~2번 확인하고 그날 새로 올라온 사진만 순서대로 내려받는 정도라, 퇴근 후 웹에서 앨범을 한 번 열어보는 것과 거의 같은 수준입니다.

---

## 어떻게 돌아가나요?

1. **키즈노트에서 새 사진·동영상 확인** (`kidsnote_client.py`)  
   일반 아이디/비밀번호나 브라우저 쿠키(`KIDSNOTE_COOKIE`)로 로그인해 새로 올라온 앨범과 알림장의 사진·동영상을 확인합니다.
   - **알림장**은 선생님이 우리 아이에게만 보내주시는 1:1 기록이라, 사진과 동영상 모두 얼굴 인식 없이 그대로 올려줍니다 (`REPORT_SKIP_FACE_MATCH=true`).
2. **앨범에서 우리 아이 얼굴 찾기** (`face_matcher.py`)  
   `ref_faces/`에 넣어둔 5~10장을 바탕으로 우리 아이의 얼굴 특징을 만들어 비교합니다. 앨범 동영상도 여러 프레임을 뽑아 우리 아이가 나오면 `.mp4` 원본을 함께 올려줍니다 (`INCLUDE_VIDEOS=true`).
   - 점수가 `0.65` 이상이면 바로 우리 아이 사진으로 저장하고 구글 포토에 올립니다.
   - `0.55` 미만이면 다른 친구 사진으로 보고 넘어갑니다.
   - `0.55 ~ 0.65` 사이의 애매한 사진은 기본으로는 `review/` 폴더에 따로 모아두고, `GEMINI_API_KEY`를 넣어두신 경우에만 Gemini가 배경·옆모습·옷차림까지 보고 한 번 더 확인해 줍니다.
3. **구글 포토 앨범에 자동 정리** (`google_photos.py`)  
   지정해 둔 구글 포토 앨범에 50장씩 묶어서 올려줍니다. 중간에 네트워크가 잠깐 끊겨도 다음 실행 때 못 올린 사진만 알아서 다시 올립니다.
   - 디스크가 계속 쌓이지 않도록, 구글 포토 업로드가 끝난 로컬 파일은 기본 **14일** 뒤에 자동으로 정리됩니다 (`LOCAL_RETENTION_DAYS=14`, `review/`는 30일).

---

## 시작하기 (기본: Windows)

### 1. 내려받기 및 설치

**Windows (기본)**  
[Python 3.11 또는 3.12](https://www.python.org/downloads/) 설치 시 `Add python.exe to PATH`를 체크한 뒤, PowerShell에서 실행하세요:
```powershell
git clone https://github.com/jaehunkim/kidsnote-auto-photo-sync.git
cd kidsnote-auto-photo-sync
powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1
```

<details>
<summary>macOS (맥미니 등) / Linux 서버 / WSL2(선택) 설치 방법</summary>

```bash
git clone https://github.com/jaehunkim/kidsnote-auto-photo-sync.git
cd kidsnote-auto-photo-sync
chmod +x scripts/setup_linux.sh
bash scripts/setup_linux.sh
```
- **macOS (맥미니 등)**: Python 3.11+ (`brew install python`)만 있으면 그대로 동작합니다.
- **Ubuntu / Debian / WSL2**: 가상환경이나 기본 라이브러리가 없다면 먼저 설치해 주세요:  
  `sudo apt update && sudo apt install -y python3-venv python3-dev build-essential libgl1 libglib2.0-0`

</details>

### 2. 우리 아이 사진 5~10장 넣기
- `ref_faces` 폴더에 아이 얼굴이 잘 나온 사진 **5~10장**을 넣어주세요. 정면, 살짝 옆모습, 웃는 표정 등 다양하게 섞어두면 훨씬 잘 알아봅니다.
- 나중에 자꾸 헷갈리는 친구가 생기면 그 사진을 `neg_faces` 폴더에 넣어두시면 됩니다.

### 3. `.env` 설정하기
설치 시 자동으로 만들어진 `.env` 파일을 메모장이나 에디터로 열어 채워주세요:
- **필수**: `KIDSNOTE_USERNAME`, `KIDSNOTE_PASSWORD` 입력 (카카오 등 소셜 로그인을 쓰신다면 브라우저에서 로그인한 뒤 `KIDSNOTE_COOKIE`를 넣어주세요)
- **선택**: 애매한 사진까지 AI로 한 번 더 보고 싶다면 [Google AI Studio](https://aistudio.google.com/apikey)에서 무료 키를 받아 `GEMINI_API_KEY=`에 넣어주세요. 비워두셔도 로컬 인식만으로 잘 돌아갑니다.

### 4. 구글 포토 연결 (처음 한 번만)
1. [Google Cloud Console](https://console.cloud.google.com/)에서 프로젝트를 하나 만들고 **Photos Library API**를 켜주세요.
2. **OAuth 동의 화면**에서 *사용자 데이터*를 고른 뒤, 범위에 `photoslibrary.appendonly`를 추가하고 **테스트 사용자**에 본인 Gmail 주소를 넣어주세요.  
   *(💡 **7일 만료 방지**: '테스트 중' 상태에서는 토큰이 7일마다 만료됩니다. **브랜딩**에 홈페이지/개인정보처리방침 URL(이 GitHub 주소 등)을 채운 뒤 **대상 → 「프로덕션으로 게시」**를 눌러두시면 심사 제출 없이도 본인 계정에서 만료 없는 영구 토큰을 쓸 수 있습니다.)*
3. **OAuth 클라이언트 ID**에서 **데스크톱 앱**으로 만든 뒤, 내려받은 JSON 파일 이름을 `gphotos_credentials.json`으로 바꿔 `data` 폴더에 넣어주세요.
4. 아래 명령어를 실행해 브라우저에서 한 번만 승인하면 끝입니다:
   ```powershell
   .\.venv\Scripts\python.exe main.py --auth-gphotos
   ```
   *(macOS / Linux는 `.venv/bin/python main.py --auth-gphotos` 실행, 원격 서버는 `ssh -L 8080:localhost:8080 user@host` 접속 후 실행)*

> [!TIP]
> **구글 포토 앨범이 오래된 사진부터 보일 때 (최신 사진 맨 위로 올리기)**  
> 구글 포토는 새 앨범을 만들면 기본 정렬이 **오래된 사진 순**으로 되어 있습니다.  
> 첫 실행 후 구글 포토 앱·웹에서 생성된 앨범을 열고 **`⋮` (더보기) → `앨범 수정` → 상단 정렬 아이콘(`⇅`) → `최신 사진 순`** 선택 후 완료(`✓`)를 한 번만 저장해 두시면, 앞으로 매일 밤 올라오는 새 사진이 항상 맨 위에 뜹니다!

---

## 자주 쓰는 명령어

*(아래는 Windows 기준이며, macOS / Linux에서는 `.\.venv\Scripts\python.exe` 대신 `.venv/bin/python`을 쓰시면 됩니다.)*

```powershell
# 키즈노트 로그인이 잘 되는지 확인
.\.venv\Scripts\python.exe main.py --list-children

# 내 컴퓨터에 있는 사진으로 얼굴 점수 미리 보기
.\.venv\Scripts\python.exe main.py --test-face C:\path\to\photo.jpg

# (선택) Gemini 2차 확인이 잘 되는지 미리 보기
.\.venv\Scripts\python.exe main.py --test-gemini C:\path\to\borderline.jpg

# 올리지 않고 인식만 시험 삼아 돌려보기
.\.venv\Scripts\python.exe main.py --dry-run

# 실제로 실행해서 구글 포토에 올리기
.\.venv\Scripts\python.exe main.py

# 예전 앨범도 특정 날짜까지 한 번에 모아두기
$env:MAX_PAGES=20; .\.venv\Scripts\python.exe main.py --full-scan --since 2026-12-01
```

---

## 매일 밤 알아서 돌아가게 해두기

### Windows 작업 스케줄러 (기본)
PowerShell에서 한 번만 실행해 두면 매일 저녁 8시에 까만 창 없이 조용히 백그라운드로 실행됩니다 (저녁 8시에 컴퓨터가 꺼져 있어도 다음에 켰을 때 자동으로 실행됩니다):
```powershell
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument '-WindowStyle Hidden -ExecutionPolicy Bypass -File "C:\경로\kidsnote-auto-photo-sync\scripts\run_windows_task.ps1"'
$trigger = New-ScheduledTaskTrigger -Daily -At 20:00
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'KidsNoteAutoSync' -Action $action -Trigger $trigger -Settings $settings -Force
```

<details>
<summary>macOS (맥미니) / Linux 서버 / WSL2(선택) 자동 실행 등록</summary>

**macOS / Linux (`crontab`)**  
`crontab -e`에 한 줄 추가 (macOS는 `/Users/<user>/...` 경로 사용):
```cron
0 20 * * * /home/<user>/kidsnote-auto-photo-sync/scripts/run_linux_cron.sh
```

**Windows WSL2 (이미 WSL2를 쓰시는 개발자용 선택 사항)**
```powershell
$action = New-ScheduledTaskAction -Execute 'wsl.exe' -Argument '-d Ubuntu-24.04 -- /home/<user>/kidsnote-auto-photo-sync/scripts/run_linux_cron.sh'
$trigger = New-ScheduledTaskTrigger -Daily -At 20:00
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'KidsNoteAutoSync' -Action $action -Trigger $trigger -Settings $settings -Force
```

</details>

---

## AI 에이전트에게 세팅을 맡길 때

직접 터미널을 만지기 번거롭다면 이 저장소 주소를 AI 코딩 에이전트에게 넘겨 세팅을 부탁해 보세요.
- **기본 환경**: Windows 네이티브 (`scripts\setup_windows.ps1` + Windows 작업 스케줄러). macOS/Linux는 `scripts/setup_linux.sh`, WSL2는 이미 WSL2 환경이 세팅된 개발자 요청 시에만 선택적으로 사용하세요.
- **준비해 주실 것 3가지**: ① 우리 아이 사진 5~10장 (`ref_faces/`), ② 키즈노트 로그인 정보 (`.env`), ③ 구글 데스크톱 OAuth JSON (`data/gphotos_credentials.json`)과 브라우저 1회 승인 (`--auth-gphotos`)
- **선택 사항**: `GEMINI_API_KEY` (없어도 1차 로컬 인식만으로 정상 동작하며, 애매한 사진은 `review/`에 모아둡니다)
- **권장 확인 순서**: `setup_windows.ps1` (또는 `setup_linux.sh`) → `--list-children` → `--dry-run` → `main.py` → 스케줄러 등록
- **개인정보 주의**: `.env`, `ref_faces/`, `neg_faces/`, `review/`, `data/`, `output/`은 `.gitignore`로 막아두었으니 절대 Git에 올리지 마세요.

---

## 라이선스

[MIT + No Capture License (MITNC-1.1)](LICENSE) (`LicenseRef-MITNC-1.1`, 원문: [the-shop/mitnc](https://github.com/the-shop/mitnc))
