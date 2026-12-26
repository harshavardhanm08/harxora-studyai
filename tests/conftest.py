import io
import os
import sys

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402


def make_pdf(pages: list[str]) -> bytes:
    """Build a minimal valid PDF with extractable text (no extra deps)."""
    objects: list[bytes] = []

    def add(content: bytes) -> int:
        objects.append(content)
        return len(objects)

    font_id = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    page_ids = []
    for text in pages:
        lines = []
        y = 760
        for raw in text.split("\n"):
            escaped = raw.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            lines.append(f"BT /F1 12 Tf 56 {y} Td ({escaped}) Tj ET")
            y -= 18
        stream = "\n".join(lines).encode("latin-1", "replace")
        content_id = add(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream))
        page_id = add(
            b"<< /Type /Page /Parent 0 0 R /MediaBox [0 0 612 792] "
            b"/Contents %d 0 R /Resources << /Font << /F1 %d 0 R >> >> >>"
            % (content_id, font_id)
        )
        page_ids.append(page_id)
    kids = b" ".join(b"%d 0 R" % pid for pid in page_ids)
    pages_id = add(b"<< /Type /Pages /Kids [%s] /Count %d >>" % (kids, len(page_ids)))
    catalog_id = add(b"<< /Type /Catalog /Pages %d 0 R >>" % pages_id)
    # Patch page parents now that the Pages object number is known.
    objects = [o.replace(b"/Parent 0 0 R", b"/Parent %d 0 R" % pages_id) for o in objects]

    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for index, content in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n%s\nendobj\n" % (index, content))
    xref_pos = out.tell()
    out.write(b"xref\n0 %d\n" % (len(objects) + 1))
    out.write(b"0000000000 65535 f \n")
    for offset in offsets:
        out.write(b"%010d 00000 n \n" % offset)
    out.write(
        b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n"
        % (len(objects) + 1, catalog_id, xref_pos)
    )
    return out.getvalue()


@pytest.fixture()
def settings(tmp_path) -> Settings:
    return Settings(
        app_env="development",
        database_path=str(tmp_path / "test.db"),
        gemini_api_key="",
        token_secret="test-secret-for-unit-tests-only-0123456789",
        upload_rate_per_min=100,
        chat_rate_per_min=100,
    )


@pytest.fixture()
def client(settings) -> TestClient:
    return TestClient(create_app(settings))


@pytest.fixture()
def session_headers(client) -> dict:
    response = client.post("/api/session")
    assert response.status_code == 200
    return {"X-Session-Token": response.json()["session_token"]}
