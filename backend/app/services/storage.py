"""Content-addressed file storage: <STORAGE_DIR>/<project_id>/<sha256><ext>."""

from __future__ import annotations

import hashlib
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import BinaryIO

from app.config import get_settings

CHUNK = 1024 * 1024


class TooLarge(Exception):
    pass


def project_dir(project_id: uuid.UUID) -> Path:
    d = Path(get_settings().storage_dir) / str(project_id)
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_stream(project_id: uuid.UUID, src: BinaryIO, suffix: str, max_bytes: int) -> tuple[Path, str, int]:
    """Stream to a temp file while hashing; move into place. Returns (path, sha256, size)."""
    h = hashlib.sha256()
    size = 0
    d = project_dir(project_id)
    with tempfile.NamedTemporaryFile(dir=d, delete=False, suffix=".part") as tmp:
        while chunk := src.read(CHUNK):
            size += len(chunk)
            if size > max_bytes:
                tmp.close()
                Path(tmp.name).unlink(missing_ok=True)
                raise TooLarge(f"file exceeds {max_bytes // (1024 * 1024)} MB")
            h.update(chunk)
            tmp.write(chunk)
    sha = h.hexdigest()
    final = d / f"{sha}{suffix}"
    if final.exists():
        Path(tmp.name).unlink(missing_ok=True)
    else:
        shutil.move(tmp.name, final)
    return final, sha, size


def page_image_path(document_path: Path, page_no: int) -> Path:
    d = document_path.parent / "pages" / document_path.stem
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{page_no}.png"
