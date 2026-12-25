"""Google Photos Library API 업로더 (photoslibrary.appendonly 스코프 사용).

2025년 이후 정책 변경으로 기존 라이브러리를 읽는 광범위 스코프는 폐지되었지만,
`photoslibrary.appendonly` 스코프를 사용하면 앱이 직접 새 앨범을 만들고
사진을 업로드하여 해당 앨범에 추가하는 작업이 공식 지원됩니다.
"""

from __future__ import annotations

import logging
import mimetypes
from pathlib import Path

import requests
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

logger = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/photoslibrary.appendonly"]
UPLOADS_URL = "https://photoslibrary.googleapis.com/v1/uploads"
ALBUMS_URL = "https://photoslibrary.googleapis.com/v1/albums"
BATCH_CREATE_URL = "https://photoslibrary.googleapis.com/v1/mediaItems:batchCreate"


class GooglePhotosAuthError(RuntimeError):
    """Google Photos OAuth 인증 또는 토큰 갱신 실패."""


class GooglePhotosUploader:
    def __init__(
        self,
        credentials_path: Path,
        token_path: Path,
        album_title: str,
        album_id_cache_path: Path,
        timeout: int = 60,
    ) -> None:
        self.credentials_path = credentials_path
        self.token_path = token_path
        self.album_title = album_title
        self.album_id_cache_path = album_id_cache_path
        self.timeout = timeout
        self._creds: Credentials | None = None

    def authorize_interactive(self, port: int = 8080) -> None:
        """최초 1회 OAuth 브라우저 인증을 수행하고 token.json을 저장합니다."""
        if not self.credentials_path.exists():
            raise FileNotFoundError(
                f"Google OAuth 클라이언트 JSON 파일을 찾을 수 없습니다: {self.credentials_path}\n"
                "Google Cloud Console에서 '데스크톱 앱' OAuth 클라이언트 ID를 생성해 저장해주세요."
            )

        flow = InstalledAppFlow.from_client_secrets_file(
            str(self.credentials_path), SCOPES
        )
        logger.info(
            "브라우저에서 아래 URL을 열어 Google 계정 권한을 승인해주세요 "
            "(원격 서버인 경우 ssh -L %d:localhost:%d 로 포트포워딩 후 접속):",
            port,
            port,
        )
        creds = flow.run_local_server(
            host="localhost",
            port=port,
            open_browser=False,
            access_type="offline",
            prompt="consent",
        )
        self.token_path.parent.mkdir(parents=True, exist_ok=True)
        self.token_path.write_text(creds.to_json(), encoding="utf-8")
        self._creds = creds
        logger.info("Google Photos 인증 토큰 저장 완료: %s", self.token_path)

    def _get_valid_token(self) -> str:
        if self._creds is None:
            if not self.token_path.exists():
                raise GooglePhotosAuthError(
                    f"Google Photos 토큰 파일({self.token_path})이 없습니다. "
                    "먼저 `python3 main.py --auth-gphotos` 를 실행해 1회 인증을 완료해주세요."
                )
            self._creds = Credentials.from_authorized_user_file(
                str(self.token_path), SCOPES
            )

        if self._creds.expired and self._creds.refresh_token:
            logger.debug("Google Photos 액세스 토큰을 갱신합니다.")
            self._creds.refresh(Request())
            self.token_path.write_text(self._creds.to_json(), encoding="utf-8")
        elif not self._creds.valid:
            raise GooglePhotosAuthError(
                "Google Photos 토큰이 만료되었거나 유효하지 않습니다. "
                "`python3 main.py --auth-gphotos` 로 재인증해주세요."
            )

        return str(self._creds.token)

    def _auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._get_valid_token()}"}

    def ensure_album_id(self) -> str | None:
        """지정된 이름의 앱 생성 앨범 ID를 반환합니다 (없으면 새로 생성 후 캐시)."""
        if not self.album_title:
            return None

        if self.album_id_cache_path.exists():
            cached = self.album_id_cache_path.read_text(encoding="utf-8").strip()
            if cached:
                return cached

        resp = requests.post(
            ALBUMS_URL,
            headers={**self._auth_headers(), "Content-Type": "application/json"},
            json={"album": {"title": self.album_title}},
            timeout=self.timeout,
        )
        resp.raise_for_status()
        album_id = str(resp.json()["id"])
        self.album_id_cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.album_id_cache_path.write_text(album_id, encoding="utf-8")
        logger.info("Google Photos 새 앨범 생성 완료: '%s' (ID=%s)", self.album_title, album_id)
        return album_id

    def _upload_bytes(self, file_path: Path) -> str:
        mime_type, _ = mimetypes.guess_type(file_path.name)
        if not mime_type:
            mime_type = (
                "video/mp4"
                if file_path.suffix.lower() in {".mp4", ".mov", ".m4v", ".avi"}
                else "image/jpeg"
            )

        headers = {
            **self._auth_headers(),
            "Content-Type": "application/octet-stream",
            "X-Goog-Upload-Content-Type": mime_type,
            "X-Goog-Upload-Protocol": "raw",
        }
        # 동영상 등 대용량 파일은 스트리밍 업로드 + 넉넉한 타임아웃 적용
        is_video = mime_type.startswith("video/")
        upload_timeout = max(self.timeout, 300) if is_video else self.timeout
        with file_path.open("rb") as f:
            resp = requests.post(
                UPLOADS_URL,
                headers=headers,
                data=f,
                timeout=upload_timeout,
            )
        resp.raise_for_status()
        return resp.text.strip()

    def upload_files(
        self, items: list[tuple[Path, str]]
    ) -> dict[Path, str]:
        """[(파일경로, 설명)] 목록을 Google Photos에 배치 업로드하고 {파일경로: mediaItemId} 반환."""
        if not items:
            return {}

        album_id = self.ensure_album_id()
        uploaded_map: dict[Path, str] = {}

        # Google Photos batchCreate는 1회 최대 50개까지 지원
        batch_size = 50
        for start in range(0, len(items), batch_size):
            chunk = items[start : start + batch_size]
            new_media_items: list[dict] = []
            chunk_paths: list[Path] = []

            for file_path, description in chunk:
                try:
                    upload_token = self._upload_bytes(file_path)
                    new_media_items.append(
                        {
                            "description": description[:1000],
                            "simpleMediaItem": {
                                "fileName": file_path.name,
                                "uploadToken": upload_token,
                            },
                        }
                    )
                    chunk_paths.append(file_path)
                except Exception as exc:
                    logger.warning("Google Photos 바이트 업로드 실패 (%s): %s", file_path.name, exc)

            if not new_media_items:
                continue

            body: dict = {"newMediaItems": new_media_items}
            if album_id:
                body["albumId"] = album_id

            resp = requests.post(
                BATCH_CREATE_URL,
                headers={**self._auth_headers(), "Content-Type": "application/json"},
                json=body,
                timeout=self.timeout,
            )
            resp.raise_for_status()
            results = resp.json().get("newMediaItemResults") or []

            for path, res in zip(chunk_paths, results):
                status = res.get("status") or {}
                code = status.get("code", 0)
                media_item = res.get("mediaItem") or {}
                media_id = str(media_item.get("id", ""))
                if code in (0, None) and media_id:
                    uploaded_map[path] = media_id
                    logger.info("  ☁ Google Photos 업로드 완료: %s", path.name)
                else:
                    logger.warning(
                        "Google Photos 항목 생성 실패 (%s): %s",
                        path.name,
                        status.get("message", status),
                    )

        return uploaded_map
