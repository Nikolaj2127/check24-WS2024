"""Tests for the FastAPI endpoints in main.py."""
import importlib
import os

import pytest
from fastapi.testclient import TestClient

from conftest import BACKEND_DIR


@pytest.fixture(scope="module")
def client():
    # main.py reads ./data/*.csv relative to the working directory.
    cwd = os.getcwd()
    os.chdir(BACKEND_DIR)
    try:
        main = importlib.import_module("main")
    finally:
        os.chdir(cwd)
    return TestClient(main.app)


BASE_REQUEST = {
    "subType": "yearly",
    "isLive": False,
    "isHighlights": False,
    "teams": ["Bayern München"],
    "tournaments": [],
    "dates": [],
}


def test_get_data_returns_all_tables(client):
    response = client.get("/getData")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"bc_game", "bc_streaming_offer", "bc_streaming_package", "merged_data"}
    assert len(body["bc_streaming_package"]) == 37


def test_solve_returns_packages_and_price(client):
    response = client.post("/solve", json=BASE_REQUEST)
    assert response.status_code == 200
    body = response.json()
    assert body["error"] == ""
    assert body["objective_value"] > 0
    assert body["selected_packages"]
    assert all(
        "Bayern München" in (row["team_home"], row["team_away"])
        for row in body["merged_data"]
    )


def test_solve_rejects_a_malformed_request(client):
    response = client.post("/solve", json={"subType": "yearly"})
    assert response.status_code == 422


def test_cors_allows_the_react_dev_server(client):
    response = client.options(
        "/solve",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_solve_rejects_an_unknown_subscription_type(client):
    response = client.post("/solve", json={**BASE_REQUEST, "subType": "weekly"})
    assert response.status_code == 422


def test_solve_reports_uncovered_games(client):
    response = client.post("/solve", json={**BASE_REQUEST, "isLive": True, "isHighlights": True})
    assert response.status_code == 200
    assert "uncovered" in response.json()
