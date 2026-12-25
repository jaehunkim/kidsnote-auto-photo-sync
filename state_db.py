"""중복 다운로드 및 재분석/재업로드 방지를 위한 SQLite 상태 저장소."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path


class StateDB:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS processed_images (
                image_id TEXT PRIMARY KEY,
                source TEXT NOT NULL,
                post_id TEXT NOT NULL,
                status TEXT NOT NULL,
                best_score REAL NOT NULL DEFAULT 0.0,
                face_count INTEGER NOT NULL DEFAULT 0,
                saved_path TEXT DEFAULT '',
                created_at TEXT DEFAULT '',
                gphotos_media_id TEXT DEFAULT '',
                processed_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS processed_posts (
                source TEXT NOT NULL,
                post_id TEXT NOT NULL,
                processed_at TEXT NOT NULL,
                PRIMARY KEY (source, post_id)
            );
            """
        )
        # 기존 DB 마이그레이션 지원 (gphotos_media_id 컬럼 추가)
        cols = {
            row[1]
            for row in self.conn.execute("PRAGMA table_info(processed_images)")
        }
        if "gphotos_media_id" not in cols:
            self.conn.execute(
                "ALTER TABLE processed_images ADD COLUMN gphotos_media_id TEXT DEFAULT ''"
            )
        self.conn.commit()

    def is_image_processed(self, image_id: str) -> bool:
        cur = self.conn.execute(
            "SELECT 1 FROM processed_images WHERE image_id = ?", (image_id,)
        )
        return cur.fetchone() is not None

    def is_post_processed(self, source: str, post_id: str) -> bool:
        cur = self.conn.execute(
            "SELECT 1 FROM processed_posts WHERE source = ? AND post_id = ?",
            (source, post_id),
        )
        return cur.fetchone() is not None

    def mark_image(
        self,
        image_id: str,
        source: str,
        post_id: str,
        status: str,
        best_score: float,
        face_count: int,
        saved_path: str = "",
        created_at: str = "",
        gphotos_media_id: str = "",
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        self.conn.execute(
            """
            INSERT OR REPLACE INTO processed_images
                (image_id, source, post_id, status, best_score, face_count,
                 saved_path, created_at, gphotos_media_id, processed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                image_id,
                source,
                post_id,
                status,
                best_score,
                face_count,
                saved_path,
                created_at,
                gphotos_media_id,
                now,
            ),
        )
        self.conn.commit()

    def mark_gphotos_uploaded(self, image_id: str, media_id: str) -> None:
        self.conn.execute(
            "UPDATE processed_images SET gphotos_media_id = ? WHERE image_id = ?",
            (media_id, image_id),
        )
        self.conn.commit()

    def get_pending_gphotos_uploads(self) -> list[tuple[str, str, str]]:
        """매칭 저장되었으나 아직 Google Photos에 올라가지 않은 (image_id, saved_path, created_at) 목록."""
        cur = self.conn.execute(
            """
            SELECT image_id, saved_path, created_at
            FROM processed_images
            WHERE status = 'matched'
              AND saved_path != ''
              AND (gphotos_media_id IS NULL OR gphotos_media_id = '')
            """
        )
        return [(row[0], row[1], row[2]) for row in cur.fetchall()]

    def mark_post(self, source: str, post_id: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        self.conn.execute(
            """
            INSERT OR REPLACE INTO processed_posts (source, post_id, processed_at)
            VALUES (?, ?, ?)
            """,
            (source, post_id, now),
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()
