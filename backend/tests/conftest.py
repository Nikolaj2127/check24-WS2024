"""Shared fixtures for the backend tests.

The toy instance below is small enough to solve by hand, so every test can
state the exact optimal package set and price it expects.
"""
import itertools
import math
import os
import sys

import pandas as pd
import pytest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA_DIR = os.path.join(BACKEND_DIR, "data")
sys.path.insert(0, BACKEND_DIR)

from mergeData import mergeData  # noqa: E402


# --------------------------------------------------------------------------
# Toy instance
#
# Packages (monthly / monthly price on a yearly plan, in cents):
#   1 Free        0  /    0
#   2 Cheap     500  /  400
#   3 Big      2000  / 1500
#   4 YearOnly    -  /  300   (no monthly plan)
#
# Offers (live, highlights):
#   game 1  A-B  T1  2024-06-01  -> 2 (1,1), 3 (1,1)
#   game 2  C-A  T1  2024-06-10  -> 3 (1,1), 4 (1,0)
#   game 3  D-E  T2  2024-07-01  -> 1 (0,1), 3 (1,1), 4 (1,1)
#   game 4  B-D  T2  2024-08-01  -> 2 (1,1), 4 (1,1)
#
# Hand-computed optima:
#   yearly, everything            -> {2, 4} = 700
#   monthly, everything           -> {2, 3} = 2500  (4 has no monthly plan)
#   yearly, highlights only       -> {3, 4} = 1800  (4 has no highlights for game 2)
#   yearly, live + highlights     -> {3, 4} = 1800
#   yearly, team E                -> {1}    (the free package)
#   yearly, tournament T2         -> {4}    = 300
# --------------------------------------------------------------------------

def _toy_frames():
    games = pd.DataFrame(
        {
            "id": [1, 2, 3, 4],
            "team_home": ["A", "C", "D", "B"],
            "team_away": ["B", "A", "E", "D"],
            "starts_at": [
                "2024-06-01 18:00:00",
                "2024-06-10 20:45:00",
                "2024-07-01 15:30:00",
                "2024-08-01 20:30:00",
            ],
            "tournament_name": ["T1", "T1", "T2", "T2"],
        }
    )
    offers = pd.DataFrame(
        [
            (1, 2, 1, 1), (1, 3, 1, 1),
            (2, 3, 1, 1), (2, 4, 1, 0),
            (3, 1, 0, 1), (3, 3, 1, 1), (3, 4, 1, 1),
            (4, 2, 1, 1), (4, 4, 1, 1),
        ],
        columns=["game_id", "streaming_package_id", "live", "highlights"],
    )
    packages = pd.DataFrame(
        {
            "id": [1, 2, 3, 4],
            "name": ["Free", "Cheap", "Big", "YearOnly"],
            "monthly_price_cents": [0, 500, 2000, math.nan],
            "monthly_price_yearly_subscription_in_cents": [0, 400, 1500, 300],
        }
    )
    return games, offers, packages


@pytest.fixture
def toy_frames():
    """The three raw tables of the toy instance, as fresh copies."""
    return _toy_frames()


@pytest.fixture
def toy_data():
    """The toy instance after mergeData, as a fresh copy per test."""
    return mergeData(*_toy_frames())


@pytest.fixture
def request_json():
    """Build a /solve request with defaults that apply no filter."""

    def _make(**overrides):
        req = {
            "subType": "yearly",
            "isLive": False,
            "isHighlights": False,
            "teams": [],
            "tournaments": [],
            "dates": [],
        }
        req.update(overrides)
        return req

    return _make


def load_real_data():
    return mergeData(
        pd.read_csv(os.path.join(DATA_DIR, "bc_game.csv")),
        pd.read_csv(os.path.join(DATA_DIR, "bc_streaming_offer.csv")),
        pd.read_csv(os.path.join(DATA_DIR, "bc_streaming_package.csv")),
    )


@pytest.fixture(scope="session")
def real_data_template():
    return load_real_data()


@pytest.fixture
def real_data(real_data_template):
    """The CHECK24 data set, merged; a fresh copy per test."""
    return real_data_template.copy()


def brute_force_optimum(data, sub_type, need_live, need_highlights):
    """Price of the cheapest package set covering every game, by trying every subset."""
    price_col = (
        "monthly_price_cents"
        if sub_type == "monthly"
        else "monthly_price_yearly_subscription_in_cents"
    )
    prices = data.groupby("streaming_package_id")[price_col].first()
    packages = list(prices.index)
    requirements = []  # one set of acceptable packages per coverage rule
    for _, rows in data.groupby("game_id"):
        if need_live and need_highlights:
            requirements.append(set(rows[rows.live == 1].streaming_package_id))
            requirements.append(set(rows[rows.highlights == 1].streaming_package_id))
        else:
            requirements.append(set(rows.streaming_package_id))
    best = math.inf
    for r in range(len(packages) + 1):
        for subset in itertools.combinations(packages, r):
            chosen = set(subset)
            if all(req & chosen for req in requirements):
                best = min(best, sum(prices[p] for p in subset))
    return best
