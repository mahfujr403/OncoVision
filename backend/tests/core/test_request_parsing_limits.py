"""
Limits that the pinned FastAPI, Starlette and python-multipart versions give.

The app has no code of its own for these cases, so the pins in
`requirements.txt` are the only protection. If a pin goes back to an older
release, these tests fail. A small separate app is used, so no database,
model or sign-in is involved.
"""

import pytest
from fastapi import FastAPI, File, Request, UploadFile
from fastapi.testclient import TestClient
from pydantic import BaseModel

# Defaults of `Request.form()` in Starlette.
MAX_FIELDS = 1_000
MAX_PART_SIZE = 1024 * 1024

URLENCODED = {"content-type": "application/x-www-form-urlencoded"}
MULTIPART = {"content-type": "multipart/form-data; boundary=b"}
IMAGE_PART = b'Content-Disposition: form-data; name="image"; filename="a.jpg"'


class Body(BaseModel):
    value: int


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()

    @app.post("/form")
    async def read_form(request: Request) -> dict:
        async with request.form() as form:
            return {"keys": list(form)}

    @app.post("/upload")
    async def read_upload(image: UploadFile = File(...)) -> dict:
        return {"name": image.filename, "size": len(await image.read())}

    @app.post("/json")
    async def read_json(body: Body) -> Body:
        return body

    @app.get("/path")
    async def read_path(request: Request) -> dict:
        return {"path": request.url.path}

    return TestClient(app, raise_server_exceptions=False)


def multipart_body(part_headers: bytes) -> bytes:
    return b"--b\r\n" + part_headers + b"\r\n\r\nx\r\n--b--\r\n"


def test_too_many_simple_form_fields_are_refused(client: TestClient) -> None:
    content = "&".join(f"field{i}=1" for i in range(MAX_FIELDS + 1))
    response = client.post("/form", content=content, headers=URLENCODED)
    assert response.status_code == 400


def test_too_large_simple_form_field_is_refused(client: TestClient) -> None:
    content = "field=" + "x" * (MAX_PART_SIZE + 1)
    response = client.post("/form", content=content, headers=URLENCODED)
    assert response.status_code == 400


def test_semicolon_does_not_split_form_fields(client: TestClient) -> None:
    response = client.post("/form", content="a=1;b=2", headers=URLENCODED)
    assert response.json()["keys"] == ["a"]


def test_upload_part_with_too_many_headers_is_refused(client: TestClient) -> None:
    extra = b"".join(b"\r\nX-%d: 1" % i for i in range(500))
    response = client.post(
        "/upload", content=multipart_body(IMAGE_PART + extra), headers=MULTIPART
    )
    assert response.status_code == 400


def test_upload_part_with_huge_header_is_refused(client: TestClient) -> None:
    extra = b"\r\nX-Long: " + b"a" * 200_000
    response = client.post(
        "/upload", content=multipart_body(IMAGE_PART + extra), headers=MULTIPART
    )
    assert response.status_code == 400


def test_host_header_cannot_change_the_path(client: TestClient) -> None:
    response = client.get("/path", headers={"host": "a.example/other?x="})
    assert response.json()["path"] == "/path"


def test_json_without_content_type_is_refused(client: TestClient) -> None:
    response = client.post("/json", content=b'{"value": 1}')
    assert response.status_code == 422


def test_normal_requests_still_work(client: TestClient) -> None:
    upload = client.post(
        "/upload", files={"image": ("scan.jpg", b"x" * 300_000, "image/jpeg")}
    )
    assert upload.json() == {"name": "scan.jpg", "size": 300_000}
    assert client.post("/json", json={"value": 1}).json() == {"value": 1}
    form = client.post("/form", data={"a": "1", "b": "2"})
    assert form.json()["keys"] == ["a", "b"]
