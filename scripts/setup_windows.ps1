# Windows 네이티브 초기 설치 스크립트 (WSL 불필요)
# 실행 방법: PowerShell에서 `powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1`
$ErrorActionPreference = "Stop"

$ProjectDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $ProjectDir

Write-Host "=== [1/4] Python 확인 및 가상환경(.venv) 생성 ===" -ForegroundColor Cyan
$pyCmd = $null
if (Get-Command py -ErrorAction SilentlyContinue) {
    $pyCmd = "py"
    $pyArgs = @("-3")
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    $pyCmd = "python"
    $pyArgs = @()
} else {
    Write-Error "Python 3가 설치되어 있지 않습니다. https://www.python.org/downloads/ 에서 Python 3.11 또는 3.12를 설치해주세요 (설치 시 'Add python.exe to PATH' 체크)."
    exit 1
}

& $pyCmd @pyArgs -m venv .venv
$venvPy = Join-Path $ProjectDir ".venv\Scripts\python.exe"

Write-Host "=== [2/4] Python 패키지 설치 ===" -ForegroundColor Cyan
& $venvPy -m pip install --upgrade pip
& $venvPy -m pip install -r requirements.txt

Write-Host "=== [3/4] 기본 폴더 및 .env 준비 ===" -ForegroundColor Cyan
foreach ($dir in @("ref_faces", "neg_faces", "review", "data", "logs", "output\son")) {
    New-Item -ItemType Directory -Path (Join-Path $ProjectDir $dir) -Force | Out-Null
}

$envFile = Join-Path $ProjectDir ".env"
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $ProjectDir ".env.example") $envFile
    Write-Host ".env 파일이 생성되었습니다." -ForegroundColor Yellow
}

Write-Host "=== [4/4] 설치 검증 ===" -ForegroundColor Cyan
& $venvPy -c "import onnxruntime, cv2, insightface, google.oauth2.credentials; print('설치 OK! ONNX:', onnxruntime.__version__, 'InsightFace:', insightface.__version__)"

Write-Host ""
Write-Host "설치가 완료되었습니다! 다음 순서로 진행하세요:" -ForegroundColor Green
Write-Host "1) $ProjectDir\ref_faces\ 폴더에 우리 아이 얼굴 사진 5~10장 넣기"
Write-Host "2) $ProjectDir\data\gphotos_credentials.json 에 Google OAuth JSON 저장"
Write-Host "3) .env 파일 열어 키즈노트 로그인 정보 입력"
Write-Host "4) .\.venv\Scripts\python.exe main.py --auth-gphotos   (최초 1회 구글 포토 인증)"
Write-Host "5) .\.venv\Scripts\python.exe main.py --dry-run        (인식 테스트)"
