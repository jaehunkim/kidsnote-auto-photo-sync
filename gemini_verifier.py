"""Gemini Vision API를 이용한 경계선(0.55~0.65) 사진 2차 정밀 판별 모듈."""

from __future__ import annotations

import base64
import io
import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path

import requests
from PIL import Image, ImageOps

logger = logging.getLogger(__name__)

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


@dataclass(frozen=True)
class VerifyResult:
    is_match: bool
    confidence: str  # "high" | "medium" | "low"
    reason: str


def _encode_resized_jpeg(image_bytes: bytes, max_side: int) -> str:
    """EXIF 회전 보정 및 리사이즈 후 base64 JPEG 문자열로 인코딩합니다."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=82, optimize=True)
    return base64.b64encode(buf.getvalue()).decode("ascii")


class GeminiVerifier:
    def __init__(
        self,
        api_key: str,
        ref_faces_dir: Path,
        model: str = "gemini-2.5-flash",
        max_refs: int = 4,
        timeout: int = 45,
    ) -> None:
        self.api_key = api_key.strip()
        self.model = model.strip() or "gemini-2.5-flash"
        self.timeout = timeout
        self.ref_b64_list = self._load_ref_images(ref_faces_dir, max_refs)

    @staticmethod
    def _load_ref_images(ref_faces_dir: Path, max_refs: int) -> list[str]:
        if not ref_faces_dir.exists():
            return []
        files = sorted(
            p
            for p in ref_faces_dir.iterdir()
            if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
        )
        if not files:
            return []

        # 다양한 사진이 골고루 뽑히도록 균등 간격으로 최대 max_refs장 선택
        if len(files) > max_refs:
            step = len(files) / max_refs
            selected = [files[int(i * step)] for i in range(max_refs)]
        else:
            selected = files

        encoded: list[str] = []
        for p in selected:
            try:
                encoded.append(_encode_resized_jpeg(p.read_bytes(), max_side=512))
            except Exception as exc:
                logger.warning("Gemini 기준 사진 인코딩 실패 (%s): %s", p.name, exc)
        logger.info("Gemini 2차 판별용 기준 사진 %d장 준비 완료.", len(encoded))
        return encoded

    def verify(self, candidate_bytes: bytes) -> VerifyResult | None:
        """경계선 후보 사진에 기준 아이가 포함되어 있는지 Gemini Vision으로 판별합니다."""
        if not self.api_key or not self.ref_b64_list:
            return None

        cand_b64 = _encode_resized_jpeg(candidate_bytes, max_side=1024)
        n_refs = len(self.ref_b64_list)

        prompt = (
            f"앞의 {n_refs}장 사진은 모두 동일한 기준 아이의 사진입니다.\n"
            "맨 마지막 사진(후보 사진) 속에 이 기준 아이 본인이 포함되어 있는지 판별해주세요.\n"
            "- 단체사진이거나 측면, 모자 착용, 웃거나 움직이는 표정일 수 있으니 눈·코·입·얼굴형·귀·머리카락 등을 종합적으로 비교하세요.\n"
            "- 비슷한 또래의 다른 친구와 헷갈리지 않도록 엄격하게 판단하세요.\n"
            '반드시 아래 JSON 형식으로만 답하세요:\n'
            '{"is_match": true 또는 false, "confidence": "high" | "medium" | "low", "reason": "한국어 한 줄 이유"}'
        )

        parts: list[dict] = [{"text": prompt}]
        for ref_b64 in self.ref_b64_list:
            parts.append({"inline_data": {"mime_type": "image/jpeg", "data": ref_b64}})
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": cand_b64}})

        models_to_try = [self.model]
        if self.model != "gemini-3.5-flash-lite":
            models_to_try.append("gemini-3.5-flash-lite")

        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self.api_key,
        }
        body = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }

        for model_name in models_to_try:
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model_name}:generateContent"
            )
            for attempt in range(1, 4):
                try:
                    resp = requests.post(
                        url,
                        headers=headers,
                        json=body,
                        timeout=self.timeout,
                    )
                    if resp.status_code in (429, 500, 503):
                        logger.warning(
                            "Gemini(%s) 일시 오류 HTTP %d (시도 %d/3), 재시도합니다...",
                            model_name,
                            resp.status_code,
                            attempt,
                        )
                        time.sleep(2 * attempt)
                        continue
                    if not resp.ok:
                        logger.warning(
                            "Gemini(%s) 호출 실패 (HTTP %d): %s",
                            model_name,
                            resp.status_code,
                            resp.text[:200],
                        )
                        break
                    data = resp.json()
                    text = (
                        data["candidates"][0]["content"]["parts"][0]["text"].strip()
                    )
                    parsed = json.loads(text)
                    return VerifyResult(
                        is_match=bool(parsed.get("is_match", False)),
                        confidence=str(parsed.get("confidence", "low")).lower(),
                        reason=str(parsed.get("reason", "")).strip(),
                    )
                except Exception as exc:
                    logger.warning(
                        "Gemini(%s) 예외 (%s, 시도 %d/3)",
                        model_name,
                        type(exc).__name__,
                        attempt,
                    )
                    time.sleep(2 * attempt)

        logger.warning("Gemini 2차 판별 모든 재시도 실패 (review 폴더로 보류)")
        return None
