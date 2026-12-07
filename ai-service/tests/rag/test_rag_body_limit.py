from fastapi import FastAPI, File, UploadFile
from fastapi.testclient import TestClient

from app.api.body_limit import BodySizeLimitMiddleware


def make_app(limit: int) -> TestClient:
    app = FastAPI()
    app.add_middleware(BodySizeLimitMiddleware, path="/up", max_bytes=limit)
    reached = {"count": 0}

    @app.post("/up")
    async def up(file: UploadFile = File(...)):
        reached["count"] += 1
        return {"size": len(await file.read())}

    @app.post("/other")
    async def other(file: UploadFile = File(...)):
        return {"size": len(await file.read())}

    app.state.reached = reached
    return TestClient(app)


def test_declared_oversize_body_gets_413_before_handler() -> None:
    client = make_app(1000)
    response = client.post("/up", files={"file": ("a.pdf", b"x" * 5000)})
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "too_large"
    assert client.app.state.reached["count"] == 0


def test_chunked_body_without_content_length_is_cut_off() -> None:
    client = make_app(1000)

    def body():
        yield b'--b\r\nContent-Disposition: form-data; name="file"; filename="a.pdf"\r\n\r\n'
        for _ in range(50):
            yield b"x" * 100
        yield b"\r\n--b--\r\n"

    response = client.post("/up", content=body(), headers={"content-type": "multipart/form-data; boundary=b"})
    assert response.status_code == 413


def test_small_body_and_other_paths_are_untouched() -> None:
    client = make_app(1000)
    assert client.post("/up", files={"file": ("a.pdf", b"x" * 10)}).json() == {"size": 10}
    assert client.post("/other", files={"file": ("a.pdf", b"x" * 5000)}).json() == {"size": 5000}
