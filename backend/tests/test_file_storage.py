from pathlib import Path

import pytest

from app.services.file_storage import (
    DOCUMENT_ALLOWED_EXTENSIONS,
    RESUME_ALLOWED_EXTENSIONS,
    FileStorageError,
    LocalFileStorage,
    sanitize_display_filename,
)


def test_save_and_delete_valid_files_uses_uuid_paths(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path / "uploads", max_size_mb=1)

    stored = storage.save_bytes(
        subdir="resumes",
        original_filename=r"C:\fakepath\My Resume.PDF",
        content=b"%PDF-1.4 dummy content",
        allowed_extensions=RESUME_ALLOWED_EXTENSIONS,
    )

    assert stored.display_name == "My Resume.PDF"
    assert stored.extension == "pdf"
    assert stored.relative_path.startswith("resumes/")
    assert stored.relative_path.endswith(".pdf")
    assert "My Resume" not in stored.relative_path

    resolved = storage.resolve_safe_path(stored.relative_path)
    assert resolved.is_file()
    assert resolved.read_bytes() == b"%PDF-1.4 dummy content"

    assert storage.delete_file(stored.relative_path) is True
    assert storage.delete_file(stored.relative_path) is False


def test_document_extensions_and_filename_sanitization(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path / "uploads", max_size_mb=1)
    assert sanitize_display_filename("../../secret/notes\x00.md") == "notes.md"

    stored = storage.save_bytes(
        subdir="documents",
        original_filename="../../career_notes.md",
        content=b"# Dummy Notes",
        allowed_extensions=DOCUMENT_ALLOWED_EXTENSIONS,
    )
    assert stored.display_name == "career_notes.md"
    assert stored.extension == "md"


def test_rejects_disallowed_type_empty_and_oversized_files(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path / "uploads", max_size_mb=1)

    with pytest.raises(FileStorageError, match="Unsupported file type"):
        storage.save_bytes(
            subdir="resumes",
            original_filename="notes.txt",
            content=b"hello",
            allowed_extensions=RESUME_ALLOWED_EXTENSIONS,
        )

    with pytest.raises(FileStorageError, match="empty"):
        storage.save_bytes(
            subdir="documents",
            original_filename="empty.txt",
            content=b"",
            allowed_extensions=DOCUMENT_ALLOWED_EXTENSIONS,
        )

    with pytest.raises(FileStorageError, match="maximum allowed size"):
        storage.save_bytes(
            subdir="documents",
            original_filename="huge.txt",
            content=b"x" * (1024 * 1024 + 1),
            allowed_extensions=DOCUMENT_ALLOWED_EXTENSIONS,
        )


def test_blocks_path_traversal_and_invalid_subdir(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path / "uploads", max_size_mb=1)

    with pytest.raises(FileStorageError, match="escapes storage directory"):
        storage.resolve_safe_path("../outside.txt")

    with pytest.raises(FileStorageError, match="Unsafe file path"):
        storage.resolve_safe_path("documents\\evil.txt")

    with pytest.raises(FileStorageError, match="Invalid storage category"):
        storage.save_bytes(
            subdir="../bad",
            original_filename="a.txt",
            content=b"hi",
            allowed_extensions=DOCUMENT_ALLOWED_EXTENSIONS,
        )
