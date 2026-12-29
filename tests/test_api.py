from pathlib import Path

from fastapi.testclient import TestClient

from filing_agent.api.main import create_app
from filing_agent.models import Answer


def test_ask_and_serve_only_listed_pdfs(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "demo_fy2025.pdf").write_bytes(b"%PDF-1.4")
    (tmp_path / "secret.pdf").write_bytes(b"no")
    client = TestClient(create_app(lambda q: Answer(found=False, text=q), raw))

    assert client.get("/").status_code == 200
    assert client.post("/ask", json={"question": "hi"}).json()["text"] == "hi"
    assert client.post("/ask", json={"question": ""}).status_code == 422
    assert client.get("/info").json() == {"documents": ["demo_fy2025.pdf"]}
    assert client.get("/documents/demo_fy2025.pdf").status_code == 200
    assert client.get("/documents/..%2Fsecret.pdf").status_code == 404
