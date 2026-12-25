"""설정 로더 모듈 (.env 기반)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


@dataclass(frozen=True)
class Config:
    username: str
    password: str
    cookie: str
    child_name: str
    child_id: str
    include_reports: bool
    report_skip_face_match: bool
    include_videos: bool
    max_pages: int
    face_model: str
    ref_faces_dir: Path
    neg_faces_dir: Path
    face_threshold: float
    review_threshold: float
    neg_margin: float
    output_dir: Path
    review_dir: Path
    data_dir: Path
    gphotos_enabled: bool
    gphotos_credentials_path: Path
    gphotos_token_path: Path
    gphotos_album_title: str
    gphotos_delete_local_after_upload: bool
    local_retention_days: int
    review_retention_days: int
    gemini_api_key: str
    gemini_model: str
    gemini_max_refs: int
    enable_media_scan: bool
    enable_notification: bool

    @property
    def db_path(self) -> Path:
        return self.data_dir / "state.db"

    @property
    def ref_cache_path(self) -> Path:
        return self.data_dir / f"ref_embeddings_{self.face_model}.npz"

    @property
    def neg_cache_path(self) -> Path:
        return self.data_dir / f"neg_embeddings_{self.face_model}.npz"

    @property
    def gphotos_album_id_cache_path(self) -> Path:
        return self.data_dir / "gphotos_album_id.txt"


def load_config(env_path: str | Path | None = None) -> Config:
    base_dir = Path(__file__).resolve().parent
    env_file = Path(env_path) if env_path else base_dir / ".env"
    if env_file.exists():
        load_dotenv(env_file)
    else:
        load_dotenv()

    def _resolve_path(raw: str, default_rel: str) -> Path:
        p = Path(raw or default_rel).expanduser()
        if not p.is_absolute():
            p = (base_dir / p).resolve()
        return p

    return Config(
        username=os.getenv("KIDSNOTE_USERNAME", "").strip(),
        password=os.getenv("KIDSNOTE_PASSWORD", "").strip(),
        cookie=os.getenv("KIDSNOTE_COOKIE", "").strip(),
        child_name=os.getenv("KIDSNOTE_CHILD_NAME", "").strip(),
        child_id=os.getenv("KIDSNOTE_CHILD_ID", "").strip(),
        include_reports=_as_bool(os.getenv("INCLUDE_REPORTS"), default=True),
        report_skip_face_match=_as_bool(
            os.getenv("REPORT_SKIP_FACE_MATCH"), default=True
        ),
        include_videos=_as_bool(os.getenv("INCLUDE_VIDEOS"), default=True),
        max_pages=max(1, int(os.getenv("MAX_PAGES", "5"))),
        face_model=os.getenv("FACE_MODEL", "buffalo_l").strip() or "buffalo_l",
        ref_faces_dir=_resolve_path(os.getenv("REF_FACES_DIR", ""), "./ref_faces"),
        neg_faces_dir=_resolve_path(os.getenv("NEG_FACES_DIR", ""), "./neg_faces"),
        face_threshold=float(os.getenv("FACE_THRESHOLD", "0.65")),
        review_threshold=float(os.getenv("REVIEW_THRESHOLD", "0.55")),
        neg_margin=float(os.getenv("NEG_MARGIN", "0.05")),
        output_dir=_resolve_path(os.getenv("OUTPUT_DIR", ""), "./output/son"),
        review_dir=_resolve_path(os.getenv("REVIEW_DIR", ""), "./output/review"),
        data_dir=_resolve_path(os.getenv("DATA_DIR", ""), "./data"),
        gphotos_enabled=_as_bool(os.getenv("GPHOTOS_ENABLED"), default=True),
        gphotos_credentials_path=_resolve_path(
            os.getenv("GPHOTOS_CREDENTIALS_PATH", ""),
            "./data/gphotos_credentials.json",
        ),
        gphotos_token_path=_resolve_path(
            os.getenv("GPHOTOS_TOKEN_PATH", ""),
            "./data/gphotos_token.json",
        ),
        gphotos_album_title=os.getenv("GPHOTOS_ALBUM_TITLE", "키즈노트").strip(),
        gphotos_delete_local_after_upload=_as_bool(
            os.getenv("GPHOTOS_DELETE_LOCAL_AFTER_UPLOAD"), default=False
        ),
        local_retention_days=int(os.getenv("LOCAL_RETENTION_DAYS", "14")),
        review_retention_days=int(os.getenv("REVIEW_RETENTION_DAYS", "30")),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash").strip()
        or "gemini-3.5-flash",
        gemini_max_refs=max(1, int(os.getenv("GEMINI_MAX_REFS", "4"))),
        enable_media_scan=_as_bool(os.getenv("ENABLE_MEDIA_SCAN"), default=False),
        enable_notification=_as_bool(os.getenv("ENABLE_NOTIFICATION"), default=False),
    )
