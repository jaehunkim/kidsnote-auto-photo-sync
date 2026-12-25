<p align="center">
  <img src="assets/logo.png" alt="KidsNote Auto Photo Sync Logo" width="180" />
</p>

<h1 align="center">KidsNote Auto Photo Sync</h1>

<p align="center">
  Automatically fetch photos from KidsNote albums & reports, recognize only your child, and upload to Google Photos
</p>

<p align="center">
  <a href="README.md">한국어</a> | <strong>English</strong>
</p>

---

- **Just 5–10 reference photos** of your child in `ref_faces/` are all you need to start.
- **100% free local face recognition** powered by InsightFace (`buffalo_l` normalized centroid). **Gemini Vision 2nd-stage verification is completely optional.**
- Includes **look-alike exclusion** (`neg_faces/`), **SQLite deduplication**, **date backfill** (`--since YYYY-MM-DD`), and scripts for **Linux `cron`**, **Windows WSL2 Task Scheduler**, and **Android Termux**.

> [!NOTE]
> **Responsible Use & Minimal Traffic Design**
> - This tool is strictly for **personal backup of your own account** and never performs aggressive, parallel, or bulk scraping against KidsNote servers.
> - Every processed post and image is tracked in a local SQLite database (`state.db`), and **pagination stops immediately upon reaching an already-processed post**.
> - At the recommended schedule (once daily), a typical run makes only **1–2 list requests plus sequential downloads of that day's new photos** — effectively identical to a parent opening the web album once a day.

---

## How It Works

1. **Fetch from KidsNote** (`kidsnote_client.py`): Logs in via credentials (`POST /api/web/login/`) or browser session cookie (`KIDSNOTE_COOKIE`, for social logins) and iterates albums/reports using cursor pagination.
2. **Stage 1 — Local Face Recognition** (`face_matcher.py`): Computes cosine similarity against the normalized centroid of your 5–10 reference photos in `ref_faces/`, while rejecting faces matching `neg_faces/`:
   - `>= 0.65` (`FACE_THRESHOLD`): Immediately matched and queued for upload (0 API cost).
   - `< 0.55` (`REVIEW_THRESHOLD`): Immediately discarded (0 API cost).
   - `0.55 ~ 0.65` (borderline):
     - **Default (without Gemini)**: Saved to `review/` for optional manual check.
     - **Optional (with `GEMINI_API_KEY`)**: Only borderline photos are sent to `gemini-3.5-flash` (with automatic retry & `gemini-3.5-flash-lite` fallback) for final verification.
3. **Upload to Google Photos** (`google_photos.py`): Uses the `photoslibrary.appendonly` scope to create/reuse an album and batch-upload matched photos (up to 50 per request), automatically retrying any transient failures on the next run.

---

## Quick Start (Linux / WSL2)

### 1. Install
```bash
git clone https://github.com/jaehunkim/kidsnote-auto-photo-sync.git
cd kidsnote-auto-photo-sync
chmod +x scripts/setup_linux.sh
bash scripts/setup_linux.sh
```
> On Ubuntu/Debian, install system prerequisites first if missing:
> `sudo apt update && sudo apt install -y python3-venv python3-dev build-essential libgl1 libglib2.0-0`

### 2. Add 5–10 Reference Photos
- Put **5–10 clear photos** of your child (front, side profile, smiling, varied lighting) into `ref_faces/`.
- *(Optional)* Put photos of look-alike classmates into `neg_faces/` to automatically exclude them.

### 3. Configure `.env`
```bash
cp .env.example .env
nano .env
```
- **Required**: `KIDSNOTE_USERNAME` / `KIDSNOTE_PASSWORD` (or `KIDSNOTE_COOKIE` for Kakao/social login accounts).
- **Optional**: Add `GEMINI_API_KEY` from [Google AI Studio](https://aistudio.google.com/apikey) to enable 2nd-stage vision verification on borderline (`0.55~0.65`) photos. Leave blank to run 100% locally for free.

### 4. One-Time Google Photos OAuth Setup
1. In [Google Cloud Console](https://console.cloud.google.com/), create a project and enable **Photos Library API**.
2. Configure **OAuth Consent Screen**: select *User data*, add scope `photoslibrary.appendonly`, and add your Gmail address under **Test users**.
3. Create an **OAuth Client ID** of type **Desktop app**, download the JSON, and save it to `data/gphotos_credentials.json`.
4. Run one-time authorization:
   ```bash
   .venv/bin/python main.py --auth-gphotos
   ```
   *(On a remote Linux server, connect with `ssh -L 8080:localhost:8080 user@host` first; on WSL2, `localhost:8080` forwards automatically to your Windows browser.)*

---

## CLI Commands

```bash
# Verify KidsNote login and list children
.venv/bin/python main.py --list-children

# Test Stage-1 local face recognition scores
.venv/bin/python main.py --test-face /path/to/photo.jpg

# (Optional) Test Stage-2 Gemini vision verification
.venv/bin/python main.py --test-gemini /path/to/borderline.jpg

# Dry-run without saving or uploading
.venv/bin/python main.py --dry-run

# Run live sync
.venv/bin/python main.py

# Backfill older albums back to a specific date
MAX_PAGES=20 .venv/bin/python main.py --full-scan --since 2026-12-01
```

---

## Scheduling

### Linux Server (`crontab`)
Run daily at 20:00:
```cron
0 20 * * * /home/<user>/kidsnote-auto-photo-sync/scripts/run_linux_cron.sh
```

### Windows WSL2 (Recommended: Windows Task Scheduler, survives reboots)
```powershell
$action = New-ScheduledTaskAction -Execute 'wsl.exe' -Argument '-d Ubuntu-24.04 -- /home/<user>/kidsnote-auto-photo-sync/scripts/run_linux_cron.sh'
$trigger = New-ScheduledTaskTrigger -Daily -At 20:00
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'KidsNoteAutoSync' -Action $action -Trigger $trigger -Settings $settings -Force
```

---

## Setup Guide for AI Agents

If you hand this repository to an AI coding agent to deploy on your behalf:
- **3 required user inputs**: (1) 5–10 reference photos in `ref_faces/`, (2) KidsNote credentials or cookie in `.env`, (3) Google Desktop OAuth JSON at `data/gphotos_credentials.json` + one-time browser approval (`--auth-gphotos`).
- **Optional input**: `GEMINI_API_KEY` (if omitted, runs purely on local InsightFace and places borderline photos in `REVIEW_DIR`).
- **Verification flow**: `bash scripts/setup_linux.sh` → `--list-children` → `--dry-run` → `main.py` → register scheduler.
- **Privacy**: `.env`, `ref_faces/`, `neg_faces/`, `review/`, `data/`, and `output/` are gitignored and must never be committed.
