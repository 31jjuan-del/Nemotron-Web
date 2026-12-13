import base64
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

import app


class FakeOpenRouterResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code
        self.headers = {"Content-Length": str(len(payload))}

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def raise_for_status(self):
        if self.status_code >= 400:
            raise app.requests.HTTPError(response=self)

    def iter_content(self, chunk_size):
        yield self.payload


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "FILES_DIR", tmp_path / "generated_files")
    app.FILES_DIR.mkdir()
    app.app.config.update(TESTING=True, MAX_CONTENT_LENGTH=6 * 1024 * 1024)
    monkeypatch.setattr(app, "API_KEY", "test-key")
    return app.app.test_client()


def encoded_file(name, content):
    return {
        "name": name,
        "base64": base64.b64encode(content).decode("ascii"),
    }


def test_plain_attachment_is_read(client):
    result = app.parse_uploaded_file(encoded_file("notes.txt", b"hello"), "Review this")
    assert "Review this" in result
    assert "hello" in result


def test_invalid_base64_is_rejected(client):
    with pytest.raises(app.UploadValidationError):
        app.parse_uploaded_file({"name": "bad.txt", "base64": "not-base64!"}, "")


def test_oversized_attachment_is_rejected(client, monkeypatch):
    monkeypatch.setattr(app, "MAX_UPLOAD_BYTES", 3)
    with pytest.raises(app.UploadValidationError, match="4 MB"):
        app.parse_uploaded_file(encoded_file("big.txt", b"four"), "")


def test_zip_bomb_ratio_content_is_skipped(client):
    archive_buffer = io.BytesIO()
    with zipfile.ZipFile(archive_buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("payload.txt", "A" * 20_000)

    result = app.parse_uploaded_file(
        encoded_file("bundle.zip", archive_buffer.getvalue()),
        "Inspect archive",
    )
    assert "Omitido por ratio de compresión" in result
    assert "A" * 500 not in result


def test_chat_rejects_non_object_history(client):
    response = client.post(
        "/chat",
        json={"prompt": "hello", "messages": "invalid"},
    )
    assert response.status_code == 400
    assert response.json["error"]


def test_missing_api_key_returns_configuration_error(client, monkeypatch):
    monkeypatch.setattr(app, "API_KEY", "")
    response = client.post("/chat", json={"prompt": "hello", "messages": []})
    assert response.status_code == 503
    assert "OPENROUTER_API_KEY" in response.json["error"]


def test_oversized_http_request_returns_json_error(client):
    app.app.config["MAX_CONTENT_LENGTH"] = 10
    response = client.post("/chat", data=b"x" * 20, content_type="application/json")
    assert response.status_code == 413
    assert response.json["error"]


def test_invalid_provider_response_is_rejected(client, monkeypatch):
    body = json.dumps({"choices": []}).encode()
    monkeypatch.setattr(
        app.requests,
        "post",
        lambda *_args, **_kwargs: FakeOpenRouterResponse(body),
    )
    response = client.post("/chat", json={"prompt": "hello", "messages": []})
    assert response.status_code == 502
    assert "OpenRouter" in response.json["error"]


def test_oversized_provider_response_is_rejected(client, monkeypatch):
    monkeypatch.setattr(app, "MAX_PROVIDER_RESPONSE_BYTES", 4)
    body = json.dumps({"choices": []}).encode()
    monkeypatch.setattr(
        app.requests,
        "post",
        lambda *_args, **_kwargs: FakeOpenRouterResponse(body),
    )
    response = client.post("/chat", json={"prompt": "hello", "messages": []})
    assert response.status_code == 502
    assert "límite" in response.json["error"]


def test_generated_file_is_saved_and_downloadable(client, monkeypatch):
    body = json.dumps({
        "choices": [{
            "message": {
                "content": "Archivo listo.\n\n[[FILE:../../hello.txt]]\ncontenido\n[[/FILE]]",
                "reasoning": "",
            }
        }]
    }).encode()
    monkeypatch.setattr(
        app.requests,
        "post",
        lambda *_args, **_kwargs: FakeOpenRouterResponse(body),
    )

    response = client.post("/chat", json={"prompt": "create file", "messages": []})
    assert response.status_code == 200
    generated = response.json["files"][0]
    assert generated["name"] == "hello.txt"
    download = client.get(generated["url"])
    assert download.status_code == 200
    assert download.data == b"contenido"


def test_self_edit_endpoint_is_not_registered(client):
    paths = {rule.rule for rule in app.app.url_map.iter_rules()}
    assert "/self-edit" not in paths


def test_auto_edit_script_exits_before_running(client):
    script = Path(app.__file__).with_name("self_improve.py")
    result = subprocess.run(
        [sys.executable, str(script)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "deshabilitada temporalmente" in result.stderr


def test_markdown_is_sanitized_in_page(client):
    response = client.get("/")
    page = response.get_data(as_text=True)
    assert "DOMPurify.sanitize(marked.parse" in page
