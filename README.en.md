<p align="center">
  <img src="assets/logo.png" alt="KidsNote Auto Photo Sync Logo" width="180" />
</p>

<h1 align="center">KidsNote Auto Photo Sync</h1>

<p align="center">
  A small helper that picks out only your child's photos from KidsNote albums and saves them neatly to Google Photos
</p>

<p align="center">
  <a href="README.md">한국어</a> | <strong>English</strong>
</p>

---

Scrolling through dozens of daycare photos on KidsNote every evening just to save the ones with your own child gets tiring pretty quickly. I built this small tool so it happens quietly in the background.

- Drop **5–10 clear photos** of your child into `ref_faces/` and you're ready to go.
- Runs **100% locally for free** using `InsightFace` — no cloud GPU or paid service needed.
- Want to catch tricky side profiles or hat photos too? You can optionally plug in a free **Gemini API key** to double-check only the borderline shots.
- If a look-alike classmate sneaks in, just drop their photo into `neg_faces/` and the script will remember to skip them next time.

> [!NOTE]
> **Built to be gentle on KidsNote's servers**
> - Please use this only for backing up your own child's photos from your personal account.
> - Every post we've already checked is saved in a local SQLite database (`state.db`), and the script stops as soon as it reaches yesterday's album.
> - Running once a day makes just 1–2 list requests plus sequential downloads of that day's new photos — pretty much the same traffic as a parent opening the web album after work.

---

## How it works

1. **Check for new KidsNote photos & videos** (`kidsnote_client.py`)  
   Signs in with your KidsNote credentials (or a browser cookie via `KIDSNOTE_COOKIE` for social login accounts) and looks for new album and daily report photos and videos.
   - Since **daily reports** are sent 1:1 for your child, attached photos and videos are uploaded directly without face filtering (`REPORT_SKIP_FACE_MATCH=true`).
2. **Spot your child in albums** (`face_matcher.py`)  
   Builds a normalized face profile from your 5–10 reference photos in `ref_faces/`. Album videos are also sampled across frames, and original `.mp4` files are uploaded whenever your child appears (`INCLUDE_VIDEOS=true`).
   - Score `>= 0.65`: Confirmed as your child and queued for Google Photos.
   - Score `< 0.55`: Skipped right away.
   - Score `0.55 ~ 0.65` (borderline): Saved to `review/` by default, or — if you added a `GEMINI_API_KEY` — double-checked by Gemini using hair, side profile, and context.
3. **Save to Google Photos** (`google_photos.py`)  
   Uploads matched photos in batches of up to 50 into your chosen Google Photos album. If a network hiccup happens, any pending photos are retried automatically on the next run.
   - To prevent local disk growth, already-uploaded local files are automatically cleaned up after **14 days** by default (`LOCAL_RETENTION_DAYS=14`, and 30 days for `review/`).

---

## Getting Started (Default: Windows)

### 1. Clone & install

**Windows (Default)**  
Install [Python 3.11 or 3.12](https://www.python.org/downloads/) (check `Add python.exe to PATH`), then run in PowerShell:
```powershell
git clone https://github.com/jaehunkim/kidsnote-auto-photo-sync.git
cd kidsnote-auto-photo-sync
powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1
```

<details>
<summary>macOS (Mac mini, etc.) / Linux server / WSL2 (optional)</summary>

```bash
git clone https://github.com/jaehunkim/kidsnote-auto-photo-sync.git
cd kidsnote-auto-photo-sync
chmod +x scripts/setup_linux.sh
bash scripts/setup_linux.sh
```
- **macOS (Mac mini, etc.)**: Works out of the box with Python 3.11+ (`brew install python`).
- **Ubuntu / Debian / WSL2**: Install base packages first if missing:  
  `sudo apt update && sudo apt install -y python3-venv python3-dev build-essential libgl1 libglib2.0-0`

</details>

### 2. Add 5–10 photos of your child
- Put **5–10 clear photos** of your child (front, slight side angle, smiling, different lighting) into `ref_faces`.
- If a look-alike friend ever gets matched by mistake, place their photo in `neg_faces` to exclude them automatically.

### 3. Fill in `.env`
Open the `.env` file created during setup:
- **Required**: `KIDSNOTE_USERNAME` and `KIDSNOTE_PASSWORD` (or `KIDSNOTE_COOKIE` if you sign in via Kakao/social login).
- **Optional**: Add a free `GEMINI_API_KEY` from [Google AI Studio](https://aistudio.google.com/apikey) if you'd like a second pair of eyes on borderline photos (`0.55~0.65`). Leave it blank to run purely locally for free.

### 4. Connect Google Photos (one-time setup)
1. In [Google Cloud Console](https://console.cloud.google.com/), create a project and enable **Photos Library API**.
2. On the **OAuth Consent Screen**, pick *User data*, add the `photoslibrary.appendonly` scope, and add your Gmail address under **Test users**.  
   *(💡 **Avoid 7-day token expiry**: Tokens issued in "Testing" mode expire every 7 days. Fill in the Homepage & Privacy Policy URLs on the **Branding** page (e.g., this GitHub repo URL) and click **Publish App** under **Audience** — no Google verification review is needed for personal use, and your refresh token will stop expiring.)*
3. Create an **OAuth Client ID** (*Desktop app*), download the JSON file, and save it as `data/gphotos_credentials.json`.
4. Run the one-time browser approval:
   ```powershell
   .\.venv\Scripts\python.exe main.py --auth-gphotos
   ```
   *(On macOS / Linux, run `.venv/bin/python main.py --auth-gphotos`; on a remote server, connect via `ssh -L 8080:localhost:8080 user@host` first.)*

> [!TIP]
> **Show newest photos at the top of your Google Photos album**  
> Google Photos sorts newly created albums **oldest first** by default.  
> After your first sync, open the album in Google Photos and click **`⋮` (More) → `Edit album` → Sort icon (`⇅`) → `Newest first`** and save (`✓`) once — every new photo synced each evening will then appear right at the top!

---

## Handy Commands

*(Examples below are for Windows. On macOS / Linux, replace `.\.venv\Scripts\python.exe` with `.venv/bin/python`.)*

```powershell
# Check KidsNote login and list children
.\.venv\Scripts\python.exe main.py --list-children

# Preview local face-recognition score on a sample photo
.\.venv\Scripts\python.exe main.py --test-face C:\path\to\photo.jpg

# (Optional) Preview Gemini's 2nd-stage check on a borderline photo
.\.venv\Scripts\python.exe main.py --test-gemini C:\path\to\borderline.jpg

# Test scan without saving or uploading anything
.\.venv\Scripts\python.exe main.py --dry-run

# Run a real sync and upload to Google Photos
.\.venv\Scripts\python.exe main.py

# Catch up on older albums back to a specific date
$env:MAX_PAGES=20; .\.venv\Scripts\python.exe main.py --full-scan --since 2026-12-01
```

---

## Let It Run Automatically Every Evening

### Windows Task Scheduler (Default)
Run once in PowerShell — runs silently every evening at 8 PM with no popup console window (and catches up automatically if your PC was asleep at 8 PM):
```powershell
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument '-WindowStyle Hidden -ExecutionPolicy Bypass -File "C:\path\to\kidsnote-auto-photo-sync\scripts\run_windows_task.ps1"'
$trigger = New-ScheduledTaskTrigger -Daily -At 20:00
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'KidsNoteAutoSync' -Action $action -Trigger $trigger -Settings $settings -Force
```

<details>
<summary>macOS (Mac mini) / Linux server / WSL2 (optional)</summary>

**macOS / Linux (`crontab`)**  
Add one line via `crontab -e` (use `/Users/<user>/...` on macOS):
```cron
0 20 * * * /home/<user>/kidsnote-auto-photo-sync/scripts/run_linux_cron.sh
```

**Windows WSL2 (optional, for developers already using WSL2)**
```powershell
$action = New-ScheduledTaskAction -Execute 'wsl.exe' -Argument '-d Ubuntu-24.04 -- /home/<user>/kidsnote-auto-photo-sync/scripts/run_linux_cron.sh'
$trigger = New-ScheduledTaskTrigger -Daily -At 20:00
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'KidsNoteAutoSync' -Action $action -Trigger $trigger -Settings $settings -Force
```

</details>

---

## Handing This Repo to an AI Agent

If you'd rather have an AI coding agent set this up for you, here's all it needs:
- **Default target**: Native Windows (`scripts\setup_windows.ps1` + Windows Task Scheduler). Use `scripts/setup_linux.sh` on macOS/Linux, and use WSL2 only if the user explicitly prefers WSL2.
- **3 things from you**: (1) 5–10 reference photos in `ref_faces/`, (2) KidsNote login info in `.env`, and (3) your Google Desktop OAuth JSON at `data/gphotos_credentials.json` + one-time browser approval (`--auth-gphotos`).
- **Optional**: `GEMINI_API_KEY` (everything works fine locally without it; borderline photos simply go to `review/`).
- **Suggested order**: `setup_windows.ps1` (or `setup_linux.sh`) → `--list-children` → `--dry-run` → `main.py` → schedule setup.
- **Privacy**: `.env`, `ref_faces/`, `neg_faces/`, `review/`, `data/`, and `output/` are all gitignored — never commit personal photos or credentials.

---

## License

[MIT + No Capture License (MITNC-1.1)](LICENSE) (`LicenseRef-MITNC-1.1`, upstream: [the-shop/mitnc](https://github.com/the-shop/mitnc))
