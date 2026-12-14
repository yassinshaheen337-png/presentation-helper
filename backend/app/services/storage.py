from __future__ import annotations

import hashlib
import re
import shutil
import uuid
from pathlib import Path
from typing import BinaryIO, Literal, Protocol

from app.core.config import get_settings
from app.core.errors import ValidationFailed

Bucket = Literal["originals", "page_images", "assets", "exports"]

_SAFE_EXT = re.compile(r"^[a-z0-9]{1,8}$")


class StorageBackend(Protocol):
    def save(self, bucket: Bucket, stream: BinaryIO, ext: str) -> tuple[str, str, int]:
        """Persist a stream. Returns (relative_path, sha256_hex, size_bytes)."""
        ...

    def absolute(self, relative_path: str) -> Path: ...

    def delete(self, relative_path: str) -> None: ...

    def exists(self, relative_path: str) -> bool: ...


class LocalStorage:
    """UUID-named files under a private storage root.

    Paths returned to callers are relative (``originals/<uuid>.pdf``); the absolute path is
    only ever computed server-side through :meth:`absolute`, which rejects traversal.
    """

    def __init__(self, root: Path | None = None) -> None:
        settings = get_settings()
        self.root = (root or settings.storage_root).resolve()

    def save(self, bucket: Bucket, stream: BinaryIO, ext: str) -> tuple[str, str, int]:
        ext = ext.lower().lstrip(".")
        if not _SAFE_EXT.match(ext):
            raise ValidationFailed("bad_extension", "Unsupported file extension.")
        target_dir = (self.root / bucket).resolve()
        target_dir.mkdir(parents=True, exist_ok=True)
        if self.root not in target_dir.parents and target_dir != self.root:
            raise ValidationFailed("bad_path", "Invalid storage location.")
        name = f"{uuid.uuid4().hex}.{ext}"
        rel = f"{bucket}/{name}"
        digest = hashlib.sha256()
        size = 0
        with open(target_dir / name, "wb") as fh:
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
                size += len(chunk)
                fh.write(chunk)
        return rel, digest.hexdigest(), size

    def save_bytes(self, bucket: Bucket, data: bytes, ext: str) -> tuple[str, str, int]:
        import io

        return self.save(bucket, io.BytesIO(data), ext)

    def absolute(self, relative_path: str) -> Path:
        if not relative_path:
            raise ValidationFailed("missing_path", "File is not available.")
        candidate = (self.root / relative_path).resolve()
        if candidate != self.root and self.root not in candidate.parents:
            raise ValidationFailed("bad_path", "Invalid storage location.")
        if not candidate.is_file():
            raise ValidationFailed("missing_file", "File no longer exists on disk.")
        return candidate

    def exists(self, relative_path: str) -> bool:
        try:
            self.absolute(relative_path)
            return True
        except ValidationFailed:
            return False

    def delete(self, relative_path: str) -> None:
        try:
            path = self.absolute(relative_path)
        except ValidationFailed:
            return
        try:
            path.unlink()
        except OSError:
            pass

    def copy_into(self, bucket: Bucket, source: Path) -> str:
        rel, _, _ = self.save(bucket, open(source, "rb"), source.suffix.lstrip(".") or "bin")
        return rel


def get_storage() -> LocalStorage:
    return LocalStorage()


def reset_bucket(bucket: Bucket) -> None:
    settings = get_settings()
    path = settings.bucket(bucket)
    shutil.rmtree(path, ignore_errors=True)
    path.mkdir(parents=True, exist_ok=True)
