"""InsightFace 기반 로컬 얼굴 인식 모듈 (top-2 평균 + neg_faces 네거티브 마킹 지원)."""

from __future__ import annotations

import hashlib
import io
import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

logger = logging.getLogger(__name__)

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


@dataclass(frozen=True)
class MatchResult:
    status: str  # "matched" | "review" | "unmatched" | "no_face"
    best_score: float
    face_count: int


def decode_image_bgr(image_bytes: bytes) -> np.ndarray:
    """바이트 데이터를 EXIF 회전 보정 후 OpenCV BGR 배열로 디코딩합니다."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        img = ImageOps.exif_transpose(img)
        rgb = img.convert("RGB")
        arr = np.asarray(rgb, dtype=np.uint8)
    return arr[:, :, ::-1].copy()


def _normalize(vec: np.ndarray) -> np.ndarray:
    norm = float(np.linalg.norm(vec))
    if norm == 0.0:
        return vec
    return vec / norm


class FaceMatcher:
    def __init__(
        self,
        model_name: str,
        ref_faces_dir: Path,
        cache_path: Path,
        neg_faces_dir: Path | None = None,
        neg_cache_path: Path | None = None,
        threshold: float = 0.58,
        review_threshold: float = 0.50,
        neg_margin: float = 0.05,
        det_size: tuple[int, int] = (640, 640),
    ) -> None:
        self.model_name = model_name
        self.ref_faces_dir = ref_faces_dir
        self.cache_path = cache_path
        self.neg_faces_dir = neg_faces_dir
        self.neg_cache_path = neg_cache_path
        self.threshold = threshold
        self.review_threshold = review_threshold
        self.neg_margin = neg_margin
        self.det_size = det_size

        from insightface.app import FaceAnalysis

        logger.info("InsightFace 모델 로드 중: %s (detection + recognition)", model_name)
        self.app = FaceAnalysis(
            name=model_name,
            providers=["CPUExecutionProvider"],
            allowed_modules=["detection", "recognition"],
        )
        self.app.prepare(ctx_id=-1, det_size=self.det_size)
        self.ref_embeddings = self._load_or_build_embeddings(
            folder=self.ref_faces_dir,
            cache_path=self.cache_path,
            label="기준",
            required=True,
        )
        assert self.ref_embeddings is not None
        # 기준 사진 수에 관계없이 임계값이 일정하도록 정규화 중심 벡터(Centroid) 사용
        self.ref_centroid = _normalize(
            np.mean(self.ref_embeddings, axis=0).astype(np.float32)
        )
        self.neg_embeddings = (
            self._load_or_build_embeddings(
                folder=self.neg_faces_dir,
                cache_path=self.neg_cache_path,
                label="제외(neg_faces)",
                required=False,
            )
            if self.neg_faces_dir and self.neg_cache_path
            else None
        )

    def _compute_fingerprint(self, files: list[Path]) -> str:
        hasher = hashlib.sha256()
        hasher.update(self.model_name.encode("utf-8"))
        for f in sorted(files):
            st = f.stat()
            hasher.update(f"{f.name}:{st.st_size}:{st.st_mtime_ns}".encode("utf-8"))
        return hasher.hexdigest()

    @staticmethod
    def _list_image_files(folder: Path) -> list[Path]:
        if not folder.exists():
            folder.mkdir(parents=True, exist_ok=True)
            return []
        return sorted(
            p
            for p in folder.iterdir()
            if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
        )

    def _load_or_build_embeddings(
        self,
        folder: Path,
        cache_path: Path,
        label: str,
        required: bool,
    ) -> np.ndarray | None:
        files = self._list_image_files(folder)
        if not files:
            if required:
                raise FileNotFoundError(
                    f"{label} 사진 폴더({folder})가 비어 있습니다. "
                    "아드님 얼굴이 잘 나온 사진 5~15장을 넣어주세요."
                )
            return None

        fingerprint = self._compute_fingerprint(files)
        if cache_path.exists():
            try:
                cached = np.load(cache_path, allow_pickle=False)
                if str(cached["fingerprint"]) == fingerprint:
                    embs = cached["embeddings"]
                    logger.info(
                        "캐시된 %s 얼굴 임베딩 %d개를 불러왔습니다.", label, len(embs)
                    )
                    return embs
            except Exception as exc:
                logger.warning("%s 임베딩 캐시 로드 실패(재생성): %s", label, exc)

        logger.info("%s 사진 %d장에서 얼굴 특징 벡터를 추출합니다...", label, len(files))
        embeddings: list[np.ndarray] = []
        for path in files:
            try:
                bgr = decode_image_bgr(path.read_bytes())
                faces = self.app.get(bgr)
                if not faces:
                    logger.warning("%s 사진에서 얼굴을 찾지 못함(건너뜀): %s", label, path.name)
                    continue
                largest_face = max(
                    faces,
                    key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]),
                )
                embeddings.append(_normalize(largest_face.embedding.astype(np.float32)))
                logger.info("  ✓ %s 등록 완료: %s", label, path.name)
            except Exception as exc:
                logger.warning("%s 사진 처리 실패(%s): %s", label, path.name, exc)

        if not embeddings:
            if required:
                raise RuntimeError(
                    f"{folder} 내 사진에서 얼굴을 하나도 검출하지 못했습니다."
                )
            return None

        matrix = np.vstack(embeddings)
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(cache_path, fingerprint=fingerprint, embeddings=matrix)
        logger.info("%s 얼굴 임베딩 %d개 생성 및 캐시 저장 완료.", label, len(matrix))
        return matrix

    def _positive_score(self, emb: np.ndarray) -> float:
        # 기준 사진 전체의 정규화 평균 중심 벡터(Centroid)와 코사인 유사도 계산
        return float(np.dot(self.ref_centroid, emb))

    def _match_bgr(self, bgr: np.ndarray) -> MatchResult:
        faces = self.app.get(bgr)
        if not faces:
            return MatchResult(status="no_face", best_score=0.0, face_count=0)

        best_score = -1.0
        for face in faces:
            emb = _normalize(face.embedding.astype(np.float32))
            pos_score = self._positive_score(emb)

            # neg_faces(다른 아이 마킹)에 등록된 얼굴과 더 비슷하면 해당 얼굴 제외
            if self.neg_embeddings is not None:
                neg_score = float(np.max(self.neg_embeddings @ emb))
                if neg_score >= pos_score - self.neg_margin:
                    logger.debug(
                        "neg_faces 제외: pos=%.3f, neg=%.3f", pos_score, neg_score
                    )
                    continue

            if pos_score > best_score:
                best_score = pos_score

        if best_score < 0:
            best_score = 0.0

        if best_score >= self.threshold:
            status = "matched"
        elif self.review_threshold > 0 and best_score >= self.review_threshold:
            status = "review"
        else:
            status = "unmatched"

        return MatchResult(
            status=status,
            best_score=round(best_score, 4),
            face_count=len(faces),
        )

    def match_bytes(self, image_bytes: bytes) -> MatchResult:
        """이미지 바이트에서 얼굴을 검출하고 기준/제외 얼굴과 비교합니다."""
        bgr = decode_image_bgr(image_bytes)
        return self._match_bgr(bgr)

    def match_video_file(
        self, video_path: Path, max_samples: int = 12
    ) -> tuple[MatchResult, bytes | None]:
        """동영상에서 균등 간격 프레임을 샘플링해 얼굴을 매칭합니다.

        반환: (최고 점수 MatchResult, 최고 점수 프레임의 JPEG 바이트 또는 None)
        """
        import cv2

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            return MatchResult(status="no_face", best_score=0.0, face_count=0), None

        try:
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            if total_frames > 0:
                step = max(1, total_frames // max_samples)
                sample_indices = list(range(0, total_frames, step))[:max_samples]
            else:
                sample_indices = list(range(0, max_samples * 30, 30))

            best_result = MatchResult(status="no_face", best_score=0.0, face_count=0)
            best_frame_bgr: np.ndarray | None = None

            for idx in sample_indices:
                cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
                ok, frame = cap.read()
                if not ok or frame is None:
                    continue
                res = self._match_bgr(frame)
                if res.status == "matched":
                    return res, None
                if res.best_score > best_result.best_score or (
                    best_result.status == "no_face" and res.status != "no_face"
                ):
                    best_result = res
                    best_frame_bgr = frame

            best_jpeg: bytes | None = None
            if best_frame_bgr is not None and best_result.status == "review":
                ok, buf = cv2.imencode(".jpg", best_frame_bgr)
                if ok:
                    best_jpeg = buf.tobytes()

            return best_result, best_jpeg
        finally:
            cap.release()
