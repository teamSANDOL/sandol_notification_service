from fastapi.testclient import TestClient

from app.main import app


def test_root() -> None:
    # with 를 쓰지 않아 lifespan(DB, poller)은 실행하지 않는다.
    response = TestClient(app).get("/")
    assert response.status_code == 200
    assert response.json() == "hello, world!"
