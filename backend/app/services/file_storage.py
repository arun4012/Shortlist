from dataclasses import dataclass
from pathlib import Path, PurePath
import re
from typing import FrozenSet
import uuid

RESUME_ALLOWED_EXTENSIONS: FrozenSet[str] = frozenset({".pdf", ".docx"})
DOCUMENT_ALLOWED_EXTENSIONS: FrozenSet[str] = frozenset({".pdf", ".docx", ".txt", ".md"})
_SAFE_SUBDIR_PATTERN = re.compile(r"^[a-z0-9_-]+$")
_CONTROL_CHAR_PATTERN = re.compile(r"[\x00-\x1f\x7f]")


class FileStorageError(ValueError):
    """Raised when an uploaded file fails validation or violates storage safety rules."""


@dataclass(frozen=True)
class StoredFile:
    display_name: str
    relative_path: str
    extension: str
    size_bytes: int


def sanitize_display_filename(raw_filename: str) -> str:
    """Strip directory paths and control characters without trusting client-supplied names."""
    if not raw_filename:
        raise FileStorageError("Filename is required.")
    normalized = raw_filename.replace("\\", "/")
    base_name = PurePath(normalized).name
    cleaned = _CONTROL_CHAR_PATTERN.sub("", base_name).strip()
    if not cleaned or cleaned in {".", ".."}:
        raise FileStorageError("Invalid filename.")
    if len(cleaned) > 255:
        stem = Path(cleaned).stem[:220]
        suffix = Path(cleaned).suffix[:30]
        cleaned = f"{stem}{suffix}"
    return cleaned


class LocalFileStorage:
    """Stores uploaded files outside the DB using UUID filenames and strict path checks."""

    def __init__(self, base_dir: Path, max_size_mb: int = 5) -> None:
        if max_size_mb <= 0:
            raise ValueError("max_size_mb must be positive")
        self._base_dir = Path(base_dir).resolve()
        self._max_size_bytes = max_size_mb * 1024 * 1024

    @property
    def max_size_bytes(self) -> int:
        return self._max_size_bytes

    def save_bytes(
        self,
        *,
        subdir: str,
        original_filename: str,
        content: bytes,
        allowed_extensions: FrozenSet[str],
    ) -> StoredFile:
        if not _SAFE_SUBDIR_PATTERN.match(subdir):
            raise FileStorageError("Invalid storage category.")

        display_name = sanitize_display_filename(original_filename)
        extension = Path(display_name).suffix.lower()
        if extension not in allowed_extensions:
            allowed_list = ", ".join(sorted(ext.lstrip(".") for ext in allowed_extensions))
            raise FileStorageError(f"Unsupported file type. Allowed types: {allowed_list}.")

        size_bytes = len(content)
        if size_bytes == 0:
            raise FileStorageError("Uploaded file is empty.")
        if size_bytes > self._max_size_bytes:
            max_mb = self._max_size_bytes // (1024 * 1024)
            raise FileStorageError(f"File exceeds maximum allowed size of {max_mb} MB.")

        relative_path = f"{subdir}/{uuid.uuid4().hex}{extension}"
        destination = self.resolve_safe_path(relative_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)

        return StoredFile(
            display_name=display_name,
            relative_path=relative_path,
            extension=extension.lstrip("."),
            size_bytes=size_bytes,
        )

    def resolve_safe_path(self, relative_path: str) -> Path:
        if not relative_path or "\\" in relative_path:
            raise FileStorageError("Unsafe file path.")
        candidate = (self._base_dir / relative_path).resolve()
        try:
            candidate.relative_to(self._base_dir)
        except ValueError as exc:
            raise FileStorageError("File path escapes storage directory.") from exc
        if candidate == self._base_dir:
            raise FileStorageError("Invalid file path.")
        return candidate

    def delete_file(self, relative_path: str) -> bool:
        target = self.resolve_safe_path(relative_path)
        if not target.is_file():
            return False
        target.unlink()
        return True
