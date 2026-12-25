"""키즈노트 앨범/알림장 자동 수집 + 아드님 얼굴 인식 + Google Photos 업로드 메인 스크립트."""

from __future__ import annotations

import argparse
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from config import Config, load_config
from face_matcher import FaceMatcher, MatchResult
from gemini_verifier import GeminiVerifier
from google_photos import GooglePhotosAuthError, GooglePhotosUploader
from kidsnote_client import (
    KidsNoteAuthError,
    KidsNoteClient,
    PhotoItem,
    parse_created_timestamp,
)
from state_db import StateDB

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("kidsnote_auto")


def _safe_filename(item: PhotoItem) -> str:
    date_part = "unknown"
    m = re.match(r"(\d{4}-\d{2}-\d{2})", item.created_at or "")
    if m:
        date_part = m.group(1)

    ext = Path(item.filename).suffix.lower()
    if item.media_type == "video":
        if ext not in {".mp4", ".mov", ".m4v", ".avi"}:
            ext = ".mp4"
    else:
        if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
            ext = ".jpg"

    clean_post = re.sub(r"[^0-9A-Za-z_-]", "", item.post_id)
    clean_img = re.sub(r"[^0-9A-Za-z_-]", "", item.image_id)
    return f"{date_part}_{item.source}_{clean_post}_{clean_img}{ext}"


def _apply_created_mtime(target: Path, created_at: str) -> None:
    ts = parse_created_timestamp(created_at)
    if ts is not None:
        try:
            os.utime(target, (ts, ts))
        except OSError:
            pass


def _save_photo(dest_dir: Path, item: PhotoItem, content: bytes) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / _safe_filename(item)
    target.write_bytes(content)
    _apply_created_mtime(target, item.created_at)
    return target


def _move_media_file(dest_dir: Path, item: PhotoItem, src_path: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / _safe_filename(item)
    shutil.move(str(src_path), str(target))
    _apply_created_mtime(target, item.created_at)
    return target


def _termux_media_scan(paths: list[Path]) -> None:
    if not paths:
        return
    scanner = shutil.which("termux-media-scan")
    if not scanner:
        return
    try:
        subprocess.run(
            [scanner, *(str(p) for p in paths)],
            check=False,
            timeout=60,
        )
        logger.info("Android 미디어 스캔 완료 (%d개 파일).", len(paths))
    except Exception as exc:
        logger.warning("termux-media-scan 실행 실패: %s", exc)


def _termux_notify(title: str, content: str) -> None:
    notifier = shutil.which("termux-notification")
    if not notifier:
        return
    try:
        subprocess.run(
            [
                notifier,
                "--id",
                "kidsnote_auto",
                "--title",
                title,
                "--content",
                content,
            ],
            check=False,
            timeout=15,
        )
    except Exception as exc:
        logger.warning("termux-notification 실행 실패: %s", exc)


def _build_gphotos_uploader(cfg: Config) -> GooglePhotosUploader:
    return GooglePhotosUploader(
        credentials_path=cfg.gphotos_credentials_path,
        token_path=cfg.gphotos_token_path,
        album_title=cfg.gphotos_album_title,
        album_id_cache_path=cfg.gphotos_album_id_cache_path,
    )


def run_auth_gphotos(cfg: Config, port: int) -> int:
    uploader = _build_gphotos_uploader(cfg)
    uploader.authorize_interactive(port=port)
    return 0


def run_test_gemini(cfg: Config, image_paths: list[str]) -> int:
    """로컬 이미지 파일들로 Gemini 2차 비전 판별을 테스트합니다."""
    if not cfg.gemini_api_key:
        logger.error(".env에 GEMINI_API_KEY가 설정되어 있지 않습니다.")
        return 1
    verifier = GeminiVerifier(
        api_key=cfg.gemini_api_key,
        ref_faces_dir=cfg.ref_faces_dir,
        model=cfg.gemini_model,
        max_refs=cfg.gemini_max_refs,
    )
    for raw in image_paths:
        p = Path(raw)
        if not p.exists():
            logger.error("파일을 찾을 수 없습니다: %s", p)
            continue
        res = verifier.verify(p.read_bytes())
        if res is None:
            print(f"[ERROR    ] -> {p.name}")
        else:
            tag = "MATCHED" if res.is_match else "UNMATCHED"
            print(f"[{tag:9s}] conf={res.confidence:6s} | {res.reason} -> {p.name}")
    return 0


def run_test_face(cfg: Config, image_paths: list[str]) -> int:
    """로컬 이미지 파일로 얼굴 인식 점수를 테스트합니다 (임계값 튜닝용)."""
    matcher = FaceMatcher(
        model_name=cfg.face_model,
        ref_faces_dir=cfg.ref_faces_dir,
        cache_path=cfg.ref_cache_path,
        neg_faces_dir=cfg.neg_faces_dir,
        neg_cache_path=cfg.neg_cache_path,
        threshold=cfg.face_threshold,
        review_threshold=cfg.review_threshold,
        neg_margin=cfg.neg_margin,
    )
    for raw in image_paths:
        p = Path(raw)
        if not p.exists():
            logger.error("파일을 찾을 수 없습니다: %s", p)
            continue
        res = matcher.match_bytes(p.read_bytes())
        print(
            f"[{res.status.upper():9s}] score={res.best_score:.4f} "
            f"(faces={res.face_count}) -> {p.name}"
        )
    return 0


def run_list_children(cfg: Config) -> int:
    """계정에 등록된 자녀 목록과 ID를 출력합니다."""
    client = KidsNoteClient()
    client.authenticate(
        username=cfg.username,
        password=cfg.password,
        cookie_header=cfg.cookie,
    )
    for c in client.get_children():
        print(f"- 이름: {c.name} | ID: {c.child_id} | 기관: {c.center_name}")
    return 0


def _upload_pending_to_gphotos(cfg: Config, db: StateDB) -> int:
    pending = db.get_pending_gphotos_uploads()
    if not pending:
        return 0

    upload_queue: list[tuple[Path, str]] = []
    path_to_image_id: dict[Path, str] = {}
    for image_id, saved_path, created_at in pending:
        p = Path(saved_path)
        if not p.exists():
            continue
        desc = f"키즈노트 자동 백업 ({created_at})" if created_at else "키즈노트 자동 백업"
        upload_queue.append((p, desc))
        path_to_image_id[p] = image_id

    if not upload_queue:
        return 0

    logger.info("Google Photos 업로드 시작: %d장", len(upload_queue))
    uploader = _build_gphotos_uploader(cfg)
    uploaded = uploader.upload_files(upload_queue)

    for path, media_id in uploaded.items():
        img_id = path_to_image_id[path]
        db.mark_gphotos_uploaded(img_id, media_id)
        if cfg.gphotos_delete_local_after_upload:
            try:
                path.unlink(missing_ok=True)
            except OSError as exc:
                logger.warning("로컬 파일 삭제 실패 (%s): %s", path.name, exc)

    return len(uploaded)


def _cleanup_old_local_files(cfg: Config, db: StateDB) -> None:
    """보관 기간(rolling retention)이 지난 로컬 파일을 정리합니다.

    - output_dir: Google Photos 업로드가 완료된 파일만 대상 (미업로드 파일 보호)
    - review_dir: 지정 일수 이상 지난 보류 파일 정리
    """
    now = time.time()

    if cfg.local_retention_days >= 0 and cfg.output_dir.exists():
        cutoff = now - cfg.local_retention_days * 86400
        # 업로드 완료된 경로 목록 조회
        cur = db.conn.execute(
            """
            SELECT saved_path FROM processed_images
            WHERE saved_path != ''
              AND gphotos_media_id IS NOT NULL
              AND gphotos_media_id != ''
            """
        )
        uploaded_paths = {Path(row[0]).resolve() for row in cur.fetchall() if row[0]}
        removed = 0
        for p in cfg.output_dir.iterdir():
            if not p.is_file():
                continue
            if p.resolve() not in uploaded_paths:
                continue
            try:
                if p.stat().st_mtime < cutoff:
                    p.unlink(missing_ok=True)
                    removed += 1
            except OSError:
                pass
        if removed:
            logger.info(
                "로컬 롤링 정리 완료: 업로드 완료된 %d일 경과 파일 %d개 삭제",
                cfg.local_retention_days,
                removed,
            )

    if cfg.review_retention_days >= 0 and cfg.review_dir.exists():
        cutoff = now - cfg.review_retention_days * 86400
        removed_rev = 0
        for p in cfg.review_dir.iterdir():
            if not p.is_file():
                continue
            try:
                if p.stat().st_mtime < cutoff:
                    p.unlink(missing_ok=True)
                    removed_rev += 1
            except OSError:
                pass
        if removed_rev:
            logger.info(
                "검토 폴더 롤링 정리 완료: %d일 경과 파일 %d개 삭제",
                cfg.review_retention_days,
                removed_rev,
            )


def run_sync(
    cfg: Config,
    full_scan: bool = False,
    dry_run: bool = False,
    since_date: str | None = None,
) -> int:
    db = StateDB(cfg.db_path)
    try:
        matcher = FaceMatcher(
            model_name=cfg.face_model,
            ref_faces_dir=cfg.ref_faces_dir,
            cache_path=cfg.ref_cache_path,
            neg_faces_dir=cfg.neg_faces_dir,
            neg_cache_path=cfg.neg_cache_path,
            threshold=cfg.face_threshold,
            review_threshold=cfg.review_threshold,
            neg_margin=cfg.neg_margin,
        )
        verifier = (
            GeminiVerifier(
                api_key=cfg.gemini_api_key,
                ref_faces_dir=cfg.ref_faces_dir,
                model=cfg.gemini_model,
                max_refs=cfg.gemini_max_refs,
            )
            if cfg.gemini_api_key
            else None
        )
        if verifier:
            logger.info("하이브리드 모드 활성화: 경계선 사진은 Gemini(%s)로 2차 판별합니다.", cfg.gemini_model)

        client = KidsNoteClient()
        try:
            client.authenticate(
                username=cfg.username,
                password=cfg.password,
                cookie_header=cfg.cookie,
            )
            child = client.resolve_child(
                child_id=cfg.child_id,
                child_name=cfg.child_name,
            )
        except KidsNoteAuthError as exc:
            logger.error("키즈노트 인증 오류: %s", exc)
            if cfg.enable_notification:
                _termux_notify("키즈노트 자동화 인증 오류", str(exc))
            return 2

        logger.info("대상 자녀: %s (ID=%s, %s)", child.name, child.child_id, child.center_name)

        sources = ["album"]
        if cfg.include_reports:
            sources.append("report")

        saved_paths: list[Path] = []
        counts = {"matched": 0, "review": 0, "unmatched": 0, "no_face": 0, "error": 0}

        for source in sources:
            logger.info("=== [%s] 최신 게시물 확인 시작 ===", source)
            for post_id, photos in client.iter_posts(
                child_id=child.child_id,
                source=source,
                max_pages=cfg.max_pages,
                include_videos=cfg.include_videos,
            ):
                if since_date and photos:
                    post_date = (photos[0].created_at or "")[:10]
                    if re.match(r"^\d{4}-\d{2}-\d{2}$", post_date) and post_date < since_date:
                        logger.info(
                            "[%s] 기준 날짜(%s) 이전 게시물(%s) 도달 -> 스캔 종료",
                            source,
                            since_date,
                            post_date,
                        )
                        break

                if db.is_post_processed(source, post_id):
                    if not full_scan:
                        logger.info(
                            "[%s] 이미 처리한 게시물(ID=%s) 도달 -> 이후 스캔 생략",
                            source,
                            post_id,
                        )
                        break
                    continue

                all_ok = True
                for item in photos:
                    if db.is_image_processed(item.image_id):
                        continue

                    skip_face = (
                        item.source == "report" and cfg.report_skip_face_match
                    )
                    img_bytes: bytes | None = None
                    gemini_bytes: bytes | None = None
                    tmp_dir_obj: tempfile.TemporaryDirectory | None = None
                    tmp_video_path: Path | None = None

                    try:
                        if item.media_type == "video":
                            tmp_dir_obj = tempfile.TemporaryDirectory()
                            tmp_video_path = Path(tmp_dir_obj.name) / _safe_filename(item)
                            client.download_to_file(item.url, tmp_video_path)
                            if skip_face:
                                result = MatchResult(status="matched", best_score=1.0, face_count=0)
                            else:
                                result, gemini_bytes = matcher.match_video_file(tmp_video_path)
                        else:
                            img_bytes = client.download_image_bytes(item.url)
                            if skip_face:
                                result = MatchResult(status="matched", best_score=1.0, face_count=0)
                            else:
                                result = matcher.match_bytes(img_bytes)
                                gemini_bytes = img_bytes
                    except Exception as exc:
                        logger.warning(
                            "미디어 처리 실패 (id=%s, type=%s): %s",
                            item.image_id,
                            item.media_type,
                            exc,
                        )
                        if tmp_dir_obj is not None:
                            tmp_dir_obj.cleanup()
                        counts["error"] += 1
                        all_ok = False
                        continue

                    # 경계선(review) 사진/영상은 Gemini Vision으로 2차 정밀 판별
                    if (
                        not skip_face
                        and result.status == "review"
                        and verifier is not None
                        and gemini_bytes is not None
                    ):
                        gres = verifier.verify(gemini_bytes)
                        if gres is not None:
                            if gres.is_match and gres.confidence in {"high", "medium"}:
                                logger.info(
                                    "  ★ [Gemini 승격] score=%.3f conf=%s (%s)",
                                    result.best_score,
                                    gres.confidence,
                                    gres.reason,
                                )
                                result = MatchResult(
                                    status="matched",
                                    best_score=result.best_score,
                                    face_count=result.face_count,
                                )
                            elif not gres.is_match:
                                logger.info(
                                    "  ✕ [Gemini 제외] score=%.3f conf=%s (%s)",
                                    result.best_score,
                                    gres.confidence,
                                    gres.reason,
                                )
                                result = MatchResult(
                                    status="unmatched",
                                    best_score=result.best_score,
                                    face_count=result.face_count,
                                )
                            else:
                                logger.info(
                                    "  ? [Gemini 보류] score=%.3f conf=%s (%s)",
                                    result.best_score,
                                    gres.confidence,
                                    gres.reason,
                                )

                    counts[result.status] += 1
                    saved_str = ""
                    tag = "알림장 직통" if skip_face else ("영상 매칭" if item.media_type == "video" else "매칭")

                    try:
                        if result.status == "matched":
                            if not dry_run:
                                if item.media_type == "video" and tmp_video_path is not None:
                                    saved_file = _move_media_file(cfg.output_dir, item, tmp_video_path)
                                else:
                                    assert img_bytes is not None
                                    saved_file = _save_photo(cfg.output_dir, item, img_bytes)
                                saved_paths.append(saved_file)
                                saved_str = str(saved_file)
                            logger.info(
                                "  ✓ [%s] score=%.3f faces=%d -> %s",
                                tag,
                                result.best_score,
                                result.face_count,
                                saved_str or "(dry-run)",
                            )
                        elif result.status == "review":
                            if not dry_run:
                                if item.media_type == "video" and tmp_video_path is not None:
                                    saved_file = _move_media_file(cfg.review_dir, item, tmp_video_path)
                                else:
                                    assert img_bytes is not None
                                    saved_file = _save_photo(cfg.review_dir, item, img_bytes)
                                saved_str = str(saved_file)
                            logger.info(
                                "  ? [검토] score=%.3f faces=%d -> %s",
                                result.best_score,
                                result.face_count,
                                saved_str or "(dry-run)",
                            )
                        else:
                            logger.debug(
                                "  - [%s] score=%.3f faces=%d (id=%s)",
                                result.status,
                                result.best_score,
                                result.face_count,
                                item.image_id,
                            )
                    finally:
                        if tmp_dir_obj is not None:
                            tmp_dir_obj.cleanup()

                    if not dry_run:
                        db.mark_image(
                            image_id=item.image_id,
                            source=item.source,
                            post_id=item.post_id,
                            status=result.status,
                            best_score=result.best_score,
                            face_count=result.face_count,
                            saved_path=saved_str,
                            created_at=item.created_at,
                        )

                if all_ok and not dry_run:
                    db.mark_post(source, post_id)

        uploaded_count = 0
        if not dry_run and cfg.gphotos_enabled:
            try:
                uploaded_count = _upload_pending_to_gphotos(cfg, db)
            except GooglePhotosAuthError as exc:
                logger.error("Google Photos 인증 오류: %s", exc)
                return 3
            except Exception as exc:
                logger.error("Google Photos 업로드 중 오류 발생 (다음 실행 시 자동 재시도): %s", exc)

        if not dry_run and cfg.enable_media_scan and saved_paths:
            _termux_media_scan(saved_paths)

        if not dry_run:
            _cleanup_old_local_files(cfg, db)

        summary = (
            f"매칭 저장: {counts['matched']}장, "
            f"구글포토 업로드: {uploaded_count}장, "
            f"검토 폴더: {counts['review']}장, "
            f"미매칭: {counts['unmatched']}장, "
            f"얼굴없음: {counts['no_face']}장, "
            f"오류: {counts['error']}장"
        )
        logger.info("동기화 완료 -> %s", summary)

        if not dry_run and cfg.enable_notification and (
            counts["matched"] > 0 or counts["review"] > 0
        ):
            _termux_notify(
                f"키즈노트 사진 {counts['matched']}장 저장됨",
                summary,
            )

        return 0
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="키즈노트 앨범/알림장 자동 수집 + 아드님 얼굴 인식 + Google Photos 업로드 도구"
    )
    parser.add_argument("--env", default=None, help=".env 파일 경로")
    parser.add_argument(
        "--auth-gphotos",
        action="store_true",
        help="Google Photos OAuth 최초 1회 인증 수행 (gphotos_token.json 생성)",
    )
    parser.add_argument(
        "--auth-port",
        type=int,
        default=8080,
        help="--auth-gphotos 시 로컬 콜백 포트 (기본값: 8080)",
    )
    parser.add_argument(
        "--full-scan",
        action="store_true",
        help="이미 처리한 게시물을 만나도 중단하지 않고 MAX_PAGES까지 전체 확인",
    )
    parser.add_argument(
        "--since",
        default=None,
        metavar="YYYY-MM-DD",
        help="지정 날짜(포함) 이후 게시물까지만 거슬러 올라가며 스캔 (예: 2026-12-01)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="파일 저장/업로드 및 DB 기록 없이 인식 결과만 테스트 출력",
    )
    parser.add_argument(
        "--list-children",
        action="store_true",
        help="키즈노트 계정에 등록된 자녀 목록 확인",
    )
    parser.add_argument(
        "--test-face",
        nargs="+",
        metavar="IMAGE",
        help="로컬 이미지 파일들로 얼굴 인식 점수 테스트",
    )
    parser.add_argument(
        "--test-gemini",
        nargs="+",
        metavar="IMAGE",
        help="로컬 이미지 파일들로 Gemini 2차 비전 판별 테스트",
    )
    args = parser.parse_args()

    cfg = load_config(args.env)

    if args.auth_gphotos:
        return run_auth_gphotos(cfg, port=args.auth_port)
    if args.test_face:
        return run_test_face(cfg, args.test_face)
    if args.test_gemini:
        return run_test_gemini(cfg, args.test_gemini)
    if args.list_children:
        return run_list_children(cfg)
    return run_sync(
        cfg,
        full_scan=args.full_scan,
        dry_run=args.dry_run,
        since_date=args.since,
    )


if __name__ == "__main__":
    sys.exit(main())
