# Windows 네이티브 작업 스케줄러용 실행 래퍼 (중복 실행 방지 + 로그 관리)
$ErrorActionPreference = "Continue"

$ProjectDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$LogDir = Join-Path $ProjectDir "logs"
$LogFile = Join-Path $LogDir "sync.log"
$VenvPy = Join-Path $ProjectDir ".venv\Scripts\python.exe"

New-Item -ItemType Directory -Path $LogDir -Force | Out-Null

# Named Mutex로 중복 실행 방지
$createdNew = $false
$mutex = New-Object System.Threading.Mutex($true, "Global\KidsNoteAutoPhotoSyncLock", [ref]$createdNew)
if (-not $createdNew) {
    $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    Add-Content -Path $LogFile -Value "[$ts] 이미 실행 중인 프로세스가 있어 건너뜁니다." -Encoding UTF8
    exit 0
}

try {
    Set-Location $ProjectDir
    $tsStart = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    Add-Content -Path $LogFile -Value "========================================" -Encoding UTF8
    Add-Content -Path $LogFile -Value "[$tsStart] 키즈노트 자동 동기화 시작 (Windows Native)" -Encoding UTF8

    $env:PYTHONIOENCODING = "utf-8"
    & $VenvPy main.py 2>&1 | ForEach-Object { $_.ToString() } | Add-Content -Path $LogFile -Encoding UTF8
    $exitCode = $LASTEXITCODE

    $tsEnd = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    Add-Content -Path $LogFile -Value "[$tsEnd] 작업 종료 (exit=$exitCode)" -Encoding UTF8

    # 로그 파일이 2,000줄 넘으면 최근 1,000줄만 유지
    $lines = Get-Content -Path $LogFile -ErrorAction SilentlyContinue
    if ($lines.Count -gt 2000) {
        $lines | Select-Object -Last 1000 | Set-Content -Path $LogFile -Encoding UTF8
    }
} finally {
    $mutex.ReleaseMutex() | Out-Null
    $mutex.Dispose()
}
