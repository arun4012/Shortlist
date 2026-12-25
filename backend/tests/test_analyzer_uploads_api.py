from io import BytesIO
from pathlib import Path
from typing import Generator

from alembic import command
from alembic.config import Config
from docx import Document as DocxDocument
from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1.analyzer import get_file_storage, get_vector_store
from app.core.config import BACKEND_DIR, Settings
from app.db.session import create_db_engine, get_db
from app.main import create_app
from app.models import Document, Resume
from app.services.document_parser import DocumentParsingError, extract_text_from_bytes
from app.services.file_storage import LocalFileStorage


def _build_minimal_pdf(text: str) -> bytes:
    """Create a tiny valid PDF 1.4 containing a single readable text line."""
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1")
    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        (
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n"
        ),
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        (
            f"5 0 obj << /Length {len(stream)} >> stream\n".encode("latin-1")
            + stream
            + b"\nendstream endobj\n"
        ),
    ]
    buffer = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(buffer))
        buffer.extend(obj)
    xref_pos = len(buffer)
    buffer.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("latin-1"))
    for offset in offsets[1:]:
        buffer.extend(f"{offset:010d} 00000 n \n".encode("latin-1"))
    buffer.extend(
        f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "latin-1"
        )
    )
    return bytes(buffer)


def _build_docx(paragraphs, table_rows=()) -> bytes:
    doc = DocxDocument()
    for line in paragraphs:
        doc.add_paragraph(line)
    if table_rows:
        table = doc.add_table(rows=len(table_rows), cols=len(table_rows[0]))
        for row_idx, row in enumerate(table_rows):
            for col_idx, cell_text in enumerate(row):
                table.rows[row_idx].cells[col_idx].text = cell_text
    stream = BytesIO()
    doc.save(stream)
    return stream.getvalue()


@pytest.fixture()
def upload_context(tmp_path: Path):
    db_path = tmp_path / "uploads_test.db"
    upload_dir = tmp_path / "uploads"
    database_url = f"sqlite:///{db_path.as_posix()}"

    alembic_config = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    alembic_config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(alembic_config, "head")

    engine = create_db_engine(database_url)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    storage = LocalFileStorage(base_dir=upload_dir, max_size_mb=1)

    app = create_app(
        settings=Settings(
            app_display_name="Test Analyzer Workspace",
            api_prefix="/api/v1",
            database_url=database_url,
            cors_origins=(),
            environment="test",
            upload_dir=str(upload_dir),
            max_upload_size_mb=1,
        )
    )

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_file_storage] = lambda: storage
    app.dependency_overrides[get_vector_store] = lambda: None

    try:
        yield TestClient(app), TestingSession, upload_dir
    finally:
        engine.dispose()


def test_upload_list_and_delete_pdf_and_docx_resumes(upload_context) -> None:
    client, testing_session, upload_dir = upload_context

    pdf_bytes = _build_minimal_pdf("Dummy Candidate Python FastAPI SQL")
    r1 = client.post(
        "/api/v1/analyzer/resumes/upload",
        files={"file": ("candidate_v1.pdf", pdf_bytes, "application/pdf")},
    )
    assert r1.status_code == 201
    resume1 = r1.json()
    assert resume1["file_name"] == "candidate_v1.pdf"
    assert resume1["version"] == 1
    assert resume1["character_count"] > 10
    assert "file_path" not in resume1
    assert "extracted_text" not in resume1

    docx_bytes = _build_docx(
        ["Dummy Engineer", "Experience building APIs"],
        table_rows=[("Skill", "Level"), ("Angular", "Working")],
    )
    r2 = client.post(
        "/api/v1/analyzer/resumes/upload",
        files={
            "file": (
                "candidate_v2.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert r2.status_code == 201
    resume2 = r2.json()
    assert resume2["version"] == 2

    with testing_session() as db:
        saved_docx = db.get(Resume, resume2["id"])
        assert saved_docx is not None
        assert "Angular | Working" in saved_docx.extracted_text
        saved_docx_path = upload_dir / saved_docx.file_path
        assert saved_docx_path.is_file()

    listing = client.get("/api/v1/analyzer/resumes")
    assert listing.status_code == 200
    assert [item["version"] for item in listing.json()] == [2, 1]

    delete_resp = client.delete(f"/api/v1/analyzer/resumes/{resume2['id']}")
    assert delete_resp.status_code == 204
    assert not saved_docx_path.exists()
    assert client.delete(f"/api/v1/analyzer/resumes/{resume2['id']}").status_code == 404


def test_upload_list_and_delete_career_documents(upload_context) -> None:
    client, testing_session, upload_dir = upload_context

    md_resp = client.post(
        "/api/v1/analyzer/documents/upload",
        files={"file": ("study_notes.md", b"\xef\xbb\xbf# System Design\r\n\r\n\r\nCaching basics.", "text/markdown")},
    )
    assert md_resp.status_code == 201
    doc1 = md_resp.json()
    assert doc1["file_type"] == "md"
    assert doc1["file_name"] == "study_notes.md"
    assert "file_path" not in doc1

    txt_resp = client.post(
        "/api/v1/analyzer/documents/upload",
        files={"file": ("interview_notes.txt", b"Prepare STAR stories.", "text/plain")},
    )
    assert txt_resp.status_code == 201
    doc2 = txt_resp.json()
    assert doc2["file_type"] == "txt"

    with testing_session() as db:
        saved_md = db.get(Document, doc1["id"])
        assert saved_md is not None
        assert "\r" not in saved_md.extracted_text
        assert "\n\n\n" not in saved_md.extracted_text
        md_disk_path = upload_dir / saved_md.file_path
        assert md_disk_path.is_file()

    listing = client.get("/api/v1/analyzer/documents")
    assert listing.status_code == 200
    assert len(listing.json()) == 2

    assert client.delete(f"/api/v1/analyzer/documents/{doc1['id']}").status_code == 204
    assert not md_disk_path.exists()
    assert client.delete(f"/api/v1/analyzer/documents/{doc1['id']}").status_code == 404


def test_rejects_corrupt_disallowed_empty_and_oversized_uploads(upload_context) -> None:
    client, _, upload_dir = upload_context

    # Disallowed resume type
    assert (
        client.post(
            "/api/v1/analyzer/resumes/upload",
            files={"file": ("notes.txt", b"hello", "text/plain")},
        ).status_code
        == 400
    )

    # Corrupt PDF leaves no file behind on disk
    bad_pdf = client.post(
        "/api/v1/analyzer/resumes/upload",
        files={"file": ("corrupt.pdf", b"not actually a pdf", "application/pdf")},
    )
    assert bad_pdf.status_code == 400
    assert not upload_dir.exists() or list(upload_dir.rglob("*")) == []

    # Corrupt DOCX
    assert (
        client.post(
            "/api/v1/analyzer/resumes/upload",
            files={"file": ("corrupt.docx", b"not a zip", "application/octet-stream")},
        ).status_code
        == 400
    )

    # Empty & whitespace-only files
    assert (
        client.post(
            "/api/v1/analyzer/documents/upload",
            files={"file": ("empty.txt", b"", "text/plain")},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/analyzer/documents/upload",
            files={"file": ("blank.md", b"   \n\n  ", "text/markdown")},
        ).status_code
        == 400
    )

    # Binary bytes disguised as .txt
    assert (
        client.post(
            "/api/v1/analyzer/documents/upload",
            files={"file": ("binary.txt", b"abc\x00def", "text/plain")},
        ).status_code
        == 400
    )

    # Oversized upload rejected with 413
    oversized = b"A" * (1024 * 1024 + 10)
    assert (
        client.post(
            "/api/v1/analyzer/documents/upload",
            files={"file": ("big.txt", oversized, "text/plain")},
        ).status_code
        == 413
    )


def test_parser_rejects_unsupported_type() -> None:
    with pytest.raises(DocumentParsingError, match="Unsupported file type"):
        extract_text_from_bytes(b"hello", "csv")
