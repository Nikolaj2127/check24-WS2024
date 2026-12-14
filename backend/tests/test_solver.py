"""Tests for solver_function, the MIP model that picks the cheapest packages."""
import random

import pandas as pd
import pytest

from conftest import brute_force_optimum
from mergeData import mergeData
from solver import solver_function


def solve(data, req):
    result = solver_function(req, data)
    assert result is not None, "SCIP backend unavailable"
    return result


def assert_every_game_covered(result, need_live=False, need_highlights=False):
    """Each game in the returned data is covered by a selected package."""
    data = pd.DataFrame(result["merged_data"])
    chosen = data[data.streaming_package_id.isin(result["selected_packages"])]
    for game_id in data.game_id.unique():
        offers = chosen[chosen.game_id == game_id]
        assert not offers.empty, f"game {game_id} not covered"
        if need_live:
            assert (offers.live == 1).any(), f"game {game_id} has no live coverage"
        if need_highlights:
            assert (offers.highlights == 1).any(), f"game {game_id} has no highlights"


# ---------------------------------------------------------------- toy optima

@pytest.mark.parametrize(
    "overrides, packages, cost",
    [
        ({}, {2, 4}, 700),
        ({"subType": "monthly"}, {2, 3}, 2500),
        ({"isLive": True}, {2, 4}, 700),
        ({"isHighlights": True}, {3, 4}, 1800),
        ({"isLive": True, "isHighlights": True}, {3, 4}, 1800),
        ({"tournaments": ["T2"]}, {4}, 300),
        ({"teams": ["A"]}, {2, 4}, 700),
    ],
    ids=["yearly", "monthly", "live", "highlights", "live+highlights",
         "tournament", "team"],
)
def test_finds_the_cheapest_package_set(toy_data, request_json, overrides, packages, cost):
    result = solve(toy_data, request_json(**overrides))
    assert result["error"] == ""
    assert set(result["selected_packages"]) == packages
    assert result["objective_value"] == cost


def test_monthly_plan_never_picks_a_yearly_only_package(toy_data, request_json):
    result = solve(toy_data, request_json(subType="monthly"))
    assert 4 not in result["selected_packages"]
    assert all(pd.notna(r["monthly_price_cents"]) for r in result["merged_data"])


def test_free_package_is_chosen_when_it_suffices(toy_data, request_json):
    # Game 3 (team E) is on the free package; the solver must not pay for it.
    result = solve(toy_data, request_json(teams=["E"]))
    assert result["selected_packages"] == [1]
    assert result["objective_value"] == 0


def test_team_filter_matches_home_and_away(toy_data, request_json):
    result = solve(toy_data, request_json(teams=["A"]))
    game_ids = {r["game_id"] for r in result["merged_data"]}
    assert game_ids == {1, 2}  # A plays at home in game 1 and away in game 2


def test_date_filter_keeps_games_inside_the_range(toy_data, request_json):
    result = solve(toy_data, request_json(dates=["2024-06-05", "2024-07-31"]))
    assert {r["game_id"] for r in result["merged_data"]} == {2, 3}


def test_live_filter_drops_highlight_only_offers(toy_data, request_json):
    result = solve(toy_data, request_json(isLive=True))
    assert all(r["live"] == 1 for r in result["merged_data"])
    assert_every_game_covered(result, need_live=True)


def test_live_and_highlights_cover_each_game_both_ways(toy_data, request_json):
    result = solve(toy_data, request_json(isLive=True, isHighlights=True))
    assert_every_game_covered(result, need_live=True, need_highlights=True)


# ------------------------------------------------------ against brute force

def random_instance(rng, n_games, n_packages):
    games = pd.DataFrame({
        "id": range(1, n_games + 1),
        "team_home": [f"H{i}" for i in range(n_games)],
        "team_away": [f"A{i}" for i in range(n_games)],
        "starts_at": ["2024-06-01 20:00:00"] * n_games,
        "tournament_name": ["T"] * n_games,
    })
    rows = []
    for g in range(1, n_games + 1):
        for p in rng.sample(range(1, n_packages + 1), rng.randint(1, min(3, n_packages))):
            rows.append((g, p, 1, 1))
    offers = pd.DataFrame(rows, columns=["game_id", "streaming_package_id", "live", "highlights"])
    prices = [rng.choice([0, rng.randint(1, 50) * 100]) for _ in range(n_packages)]
    packages = pd.DataFrame({
        "id": range(1, n_packages + 1),
        "name": [f"P{i}" for i in range(1, n_packages + 1)],
        "monthly_price_cents": prices,
        "monthly_price_yearly_subscription_in_cents": prices,
    })
    return mergeData(games, offers, packages)


@pytest.mark.parametrize("seed", range(50))
def test_matches_brute_force_on_random_instances(seed, request_json):
    rng = random.Random(seed)
    data = random_instance(rng, n_games=rng.randint(3, 15), n_packages=rng.randint(2, 9))
    expected = brute_force_optimum(data.copy(), "yearly", False, False)
    result = solve(data, request_json())
    assert result["objective_value"] == pytest.approx(expected)
    assert_every_game_covered(result)


# ------------------------------------------------------------- real data

def test_full_data_set_is_solved_and_covered(real_data, request_json):
    result = solve(real_data, request_json())
    assert result["error"] == ""
    assert len(result["selected_packages"]) > 0
    assert_every_game_covered(result)


@pytest.mark.parametrize("team", ["Deutschland", "1. FC Saarbrücken", "SSC Neapel", "Fenerbahce Istanbul"])
def test_single_team_matches_brute_force(real_data, request_json, team):
    filtered = real_data[(real_data.team_home == team) | (real_data.team_away == team)]
    if filtered.streaming_package_id.nunique() > 16:
        pytest.skip("too many packages to brute-force")
    expected = brute_force_optimum(filtered.copy(), "yearly", False, False)
    result = solve(real_data, request_json(teams=[team]))
    assert result["objective_value"] == pytest.approx(expected)


# ------------------------------------------------- formerly known bugs

def test_live_and_highlights_on_full_data_returns_a_result(real_data, request_json):
    # 90 games have no live offer; they must not make the whole model infeasible.
    result = solve(real_data, request_json(isLive=True, isHighlights=True))
    assert result["error"] == ""
    assert result["selected_packages"]


def test_games_that_cannot_be_covered_are_reported(toy_frames, request_json):
    games, offers, packages = toy_frames
    offers = offers[~((offers.game_id == 2) & (offers.streaming_package_id == 3))]
    # Game 2 is now only offered live by package 4, without highlights.
    result = solve(mergeData(games, offers, packages),
                   request_json(isLive=True, isHighlights=True))
    assert result["error"] == ""
    assert result["uncovered"] == [{"game_id": 2, "missing": "highlights"}]
    assert set(result["selected_packages"]) == {2, 4}  # still the cheapest cover of the rest


def test_solver_does_not_change_the_input_data(toy_data, request_json):
    before = toy_data.copy()
    solve(toy_data, request_json())
    pd.testing.assert_frame_equal(toy_data, before)


def test_objective_is_the_real_price(toy_data, request_json):
    # Free packages carry 1 cent inside the model only; the reported price is 0.
    result = solve(toy_data, request_json(teams=["E"]))
    assert result["selected_packages"] == [1]
    assert result["objective_value"] == 0


def test_date_filter_includes_games_on_the_end_date(toy_data, request_json):
    dates = ["2024-06-01T00:00:00.000Z", "2024-06-10T00:00:00.000Z"]
    result = solve(toy_data, request_json(dates=dates))
    assert {r["game_id"] for r in result["merged_data"]} == {1, 2}


def test_date_filter_reads_the_pickers_local_midnight(toy_data, request_json):
    # The picker sends local midnight in UTC: 10 June in Germany is 2024-06-09T22:00Z.
    dates = ["2024-05-31T22:00:00.000Z", "2024-06-09T22:00:00.000Z"]
    result = solve(toy_data, request_json(dates=dates))
    assert {r["game_id"] for r in result["merged_data"]} == {1, 2}


def test_unknown_subscription_type_is_rejected_cleanly(toy_data, request_json):
    result = solve(toy_data, request_json(subType="weekly"))
    assert result["error"] != ""
    assert result["selected_packages"] == []
