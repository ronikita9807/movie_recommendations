import pytest
from fastapi.testclient import TestClient

from apps.routers.api.security import API_KEY_HEADER

pytestmark = pytest.mark.integration

PROTECTED = [
    ("GET", "/movies/by_name/x"),
    ("POST", "/user"),
    ("GET", "/reviews/by_user_name/x"),
    ("DELETE", "/movies"),
]


@pytest.mark.parametrize(("method", "path"), PROTECTED)
def test_request_without_api_key_returns_401(
    client: TestClient, method: str, path: str
) -> None:
    response = client.request(method, path, headers={API_KEY_HEADER: ""})

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid or missing API key"}


def test_request_with_wrong_api_key_returns_401(client: TestClient) -> None:
    response = client.get("/movies/by_name/x", headers={API_KEY_HEADER: "wrong"})

    assert response.status_code == 401


def test_docs_are_public(client: TestClient) -> None:
    for path in ("/docs", "/openapi.json", "/ui"):
        assert client.get(path, headers={API_KEY_HEADER: ""}).status_code == 200


def test_health_without_api_key_returns_ok(client: TestClient) -> None:
    response = client.get("/health", headers={API_KEY_HEADER: ""})

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
