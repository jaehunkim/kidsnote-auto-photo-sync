"""키즈노트 웹 비공식 API 클라이언트 (로그인/쿠키 인증 + 앨범·알림장 사진 조회)."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterator

import requests

logger = logging.getLogger(__name__)

BASE_URL = "https://www.kidsnote.com"
USER_AGENT = (
    "Mozilla/5.0 (Linux; Android 13; Tablet) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


class KidsNoteAuthError(RuntimeError):
    """키즈노트 인증 실패 또는 세션 만료 오류."""


@dataclass(frozen=True)
class ChildInfo:
    child_id: str
    name: str
    center_name: str = ""


@dataclass(frozen=True)
class PhotoItem:
    source: str  # "album" | "report"
    post_id: str
    image_id: str
    url: str
    filename: str
    created_at: str
    title: str
    media_type: str = "image"  # "image" | "video"


class KidsNoteClient:
    def __init__(self, timeout: int = 30) -> None:
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": USER_AGENT,
                "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8",
                "Referer": f"{BASE_URL}/",
            }
        )

    def authenticate(
        self,
        username: str = "",
        password: str = "",
        cookie_header: str = "",
    ) -> None:
        """쿠키 또는 아이디/비밀번호로 키즈노트 세션을 인증합니다."""
        if cookie_header:
            logger.info("KIDSNOTE_COOKIE를 사용하여 세션 인증을 시도합니다.")
            self._apply_cookie_header(cookie_header)
            # 세션 유효성 검증
            self.get_children()
            return

        if not username or not password:
            raise KidsNoteAuthError(
                ".env에 KIDSNOTE_USERNAME/KIDSNOTE_PASSWORD 또는 KIDSNOTE_COOKIE를 설정해주세요."
            )

        logger.info("키즈노트 아이디/비밀번호 로그인을 시도합니다.")
        # 세션 쿠키/CSRF 초기화를 위해 로그인 페이지 선접속
        login_page_url = f"{BASE_URL}/login"
        page_resp = self.session.get(login_page_url, timeout=self.timeout)
        page_resp.raise_for_status()

        csrf_token = self.session.cookies.get("csrftoken", "")
        headers = {
            "Referer": login_page_url,
            "Origin": BASE_URL,
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Cache-Control": "no-cache, no-store",
            "Pragma": "no-cache",
        }
        if csrf_token:
            headers["X-CSRFToken"] = csrf_token

        login_api_url = f"{BASE_URL}/api/web/login/"
        payload = {
            "username": username,
            "password": password,
            "remember_me": True,
        }
        post_resp = self.session.post(
            login_api_url,
            json=payload,
            headers=headers,
            timeout=self.timeout,
        )
        if post_resp.status_code in (400, 401, 403):
            err_detail = ""
            try:
                err_json = post_resp.json()
                err_detail = f" ({err_json.get('err_code') or err_json.get('detail') or err_json})"
            except ValueError:
                pass
            raise KidsNoteAuthError(
                f"키즈노트 로그인 실패 (HTTP {post_resp.status_code}){err_detail}. "
                "아이디/비밀번호를 확인하거나 2단계 인증 계정은 KIDSNOTE_COOKIE를 사용해주세요."
            )
        post_resp.raise_for_status()

        # 로그인 후 /api/v1/me/info/로 정상 로그인 여부 확인
        self.get_children()
        logger.info("키즈노트 로그인 성공.")

    def _apply_cookie_header(self, cookie_header: str) -> None:
        for pair in cookie_header.split(";"):
            pair = pair.strip()
            if not pair or "=" not in pair:
                continue
            key, val = pair.split("=", 1)
            self.session.cookies.set(
                key.strip(), val.strip(), domain="www.kidsnote.com"
            )

    def _get_json(self, url: str, params: dict | None = None) -> dict:
        resp = self.session.get(
            url,
            params=params,
            headers={"Accept": "application/json"},
            timeout=self.timeout,
        )
        if resp.status_code in (401, 403):
            raise KidsNoteAuthError(
                f"인증이 만료되었거나 권한이 없습니다 (HTTP {resp.status_code}). "
                "로그인 정보 또는 KIDSNOTE_COOKIE를 갱신해주세요."
            )
        resp.raise_for_status()
        try:
            return resp.json()
        except ValueError as exc:
            raise KidsNoteAuthError(
                "API 응답이 JSON 형식이 아닙니다. 로그인 세션이 만료되었을 수 있습니다."
            ) from exc

    def get_children(self) -> list[ChildInfo]:
        """계정에 등록된 자녀 목록을 조회합니다."""
        data = self._get_json(f"{BASE_URL}/api/v1/me/info/")
        raw_children = data.get("children") or []
        children: list[ChildInfo] = []
        for item in raw_children:
            cid = str(item.get("id", "")).strip()
            name = str(item.get("name", "")).strip()
            center = ""
            enrollment = item.get("enrollment") or {}
            if isinstance(enrollment, dict):
                center = str(enrollment.get("center_name", "")).strip()
            if cid:
                children.append(ChildInfo(child_id=cid, name=name, center_name=center))
        if not children:
            raise KidsNoteAuthError(
                "자녀 정보를 찾을 수 없습니다. 계정 로그인 상태를 확인해주세요."
            )
        return children

    def resolve_child(self, child_id: str = "", child_name: str = "") -> ChildInfo:
        """설정값에 맞는 자녀를 선택합니다."""
        children = self.get_children()
        if child_id:
            for c in children:
                if c.child_id == child_id:
                    return c
            raise ValueError(
                f"KIDSNOTE_CHILD_ID={child_id}에 해당하는 자녀를 찾을 수 없습니다. "
                f"조회된 목록: {children}"
            )
        if child_name:
            for c in children:
                if c.name == child_name:
                    return c
            raise ValueError(
                f"KIDSNOTE_CHILD_NAME={child_name}에 해당하는 자녀를 찾을 수 없습니다. "
                f"조회된 목록: {children}"
            )
        selected = children[0]
        if len(children) > 1:
            logger.warning(
                "등록된 자녀가 %d명입니다. 첫 번째 자녀(%s, ID=%s)를 선택합니다. "
                "특정 자녀를 지정하려면 .env에 KIDSNOTE_CHILD_NAME을 입력하세요.",
                len(children),
                selected.name,
                selected.child_id,
            )
        return selected

    def iter_posts(
        self,
        child_id: str,
        source: str = "album",
        max_pages: int = 5,
        page_size: int = 20,
        include_videos: bool = True,
    ) -> Iterator[tuple[str, list[PhotoItem]]]:
        """앨범 또는 알림장 게시물 단위로 (post_id, PhotoItem 목록)을 최신순으로 반환합니다."""
        endpoint = "albums" if source == "album" else "reports"
        base_endpoint_url = f"{BASE_URL}/api/v1_2/children/{child_id}/{endpoint}/"
        next_url: str | None = base_endpoint_url
        params: dict | None = {"tz": "Asia/Seoul", "page_size": page_size}

        for page in range(1, max_pages + 1):
            if not next_url:
                break
            logger.debug("[%s] %d페이지 조회: %s", source, page, next_url)
            data = self._get_json(next_url, params=params)

            results = data.get("results") or []
            if not results:
                break

            for post in results:
                post_id = str(post.get("id", "")).strip()
                if not post_id:
                    continue
                created = str(
                    post.get("date_written")
                    or post.get("created")
                    or post.get("modified")
                    or ""
                )
                title = str(post.get("title") or post.get("content") or "").strip()
                items = self._extract_images(source, post_id, created, title, post)
                if include_videos:
                    items.extend(
                        self._extract_videos(source, post_id, created, title, post)
                    )
                yield post_id, items

            raw_next = data.get("next")
            if not raw_next:
                next_url = None
            elif isinstance(raw_next, str) and raw_next.startswith(("http://", "https://")):
                next_url = raw_next
                params = None
            elif isinstance(raw_next, str) and raw_next.startswith("/"):
                next_url = f"{BASE_URL}{raw_next}"
                params = None
            else:
                # 키즈노트 v1_2 API는 next에 base64 커서 문자열을 반환하며 page 파라미터로 전달함
                next_url = base_endpoint_url
                params = {
                    "tz": "Asia/Seoul",
                    "page_size": page_size,
                    "page": str(raw_next),
                }

    @staticmethod
    def _extract_images(
        source: str, post_id: str, created: str, title: str, post: dict
    ) -> list[PhotoItem]:
        raw_images = post.get("attached_images") or []
        items: list[PhotoItem] = []
        for idx, img in enumerate(raw_images):
            if not isinstance(img, dict):
                continue
            url = (
                img.get("original")
                or img.get("large_resize")
                or img.get("file_url")
                or img.get("url")
                or ""
            )
            if not url:
                continue
            image_id = str(img.get("id") or f"{post_id}_{idx}")
            filename = str(img.get("original_file_name") or f"{image_id}.jpg")
            items.append(
                PhotoItem(
                    source=source,
                    post_id=post_id,
                    image_id=image_id,
                    url=url,
                    filename=filename,
                    created_at=created,
                    title=title[:40],
                )
            )
        return items

    @staticmethod
    def _extract_videos(
        source: str, post_id: str, created: str, title: str, post: dict
    ) -> list[PhotoItem]:
        raw_videos: list[dict] = []
        single = post.get("attached_video")
        if isinstance(single, dict):
            raw_videos.append(single)
        multi = post.get("attached_videos")
        if isinstance(multi, list):
            raw_videos.extend(v for v in multi if isinstance(v, dict))

        items: list[PhotoItem] = []
        for idx, vid in enumerate(raw_videos):
            url = (
                vid.get("high")
                or vid.get("download_url")
                or vid.get("low")
                or vid.get("original")
                or ""
            )
            if not url:
                continue
            vid_id = str(vid.get("id") or f"{post_id}_{idx}")
            filename = str(vid.get("original_file_name") or f"video_{vid_id}.mp4")
            items.append(
                PhotoItem(
                    source=source,
                    post_id=post_id,
                    image_id=f"video_{vid_id}",
                    url=url,
                    filename=filename,
                    created_at=created,
                    title=title[:40],
                    media_type="video",
                )
            )
        return items

    def download_image_bytes(self, url: str) -> bytes:
        resp = self.session.get(url, timeout=self.timeout)
        resp.raise_for_status()
        return resp.content

    def download_to_file(self, url: str, dest_path: Path) -> None:
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        with self.session.get(url, stream=True, timeout=max(self.timeout, 120)) as resp:
            resp.raise_for_status()
            with dest_path.open("wb") as f:
                for chunk in resp.iter_content(chunk_size=1024 * 256):
                    if chunk:
                        f.write(chunk)


def parse_created_timestamp(created_str: str) -> float | None:
    """키즈노트 날짜 문자열을 UNIX 타임스탬프로 변환합니다 (파일 수정시간 보존용)."""
    if not created_str:
        return None
    cleaned = created_str.strip().replace("Z", "+00:00")
    for fmt in (None, "%Y-%m-%d", "%Y-%m-%d %H:%M:%S"):
        try:
            if fmt is None:
                return datetime.fromisoformat(cleaned).timestamp()
            return datetime.strptime(cleaned[:19], fmt).timestamp()
        except ValueError:
            continue
    return None
