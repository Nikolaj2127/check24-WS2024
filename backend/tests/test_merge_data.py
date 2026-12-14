"""Tests for mergeData: joining games, offers and packages into one table."""
from mergeData import mergeData


def test_one_row_per_offer(toy_frames):
    games, offers, packages = toy_frames
    merged = mergeData(games, offers, packages)
    assert len(merged) == len(offers)


def test_rows_carry_game_and_package_columns(toy_frames):
    merged = mergeData(*toy_frames)
    for column in [
        "game_id", "team_home", "team_away", "starts_at", "tournament_name",
        "streaming_package_id", "live", "highlights", "name",
        "monthly_price_cents", "monthly_price_yearly_subscription_in_cents",
    ]:
        assert column in merged.columns


def test_offer_is_matched_to_the_right_package(toy_frames):
    merged = mergeData(*toy_frames)
    row = merged[(merged.game_id == 2) & (merged.streaming_package_id == 4)].iloc[0]
    assert row["name"] == "YearOnly"
    assert row["monthly_price_yearly_subscription_in_cents"] == 300
    assert row["team_home"] == "C"


def test_games_without_offers_are_dropped(toy_frames):
    games, offers, packages = toy_frames
    games.loc[len(games)] = [99, "X", "Y", "2024-09-01 20:00:00", "T3"]
    merged = mergeData(games, offers, packages)
    assert 99 not in set(merged.game_id)


def test_real_data_merges_completely(real_data_template):
    # Every offer in the CSV points at a known game and a known package.
    assert len(real_data_template) == 32439
    assert real_data_template.streaming_package_id.nunique() == 36  # of 37 packages
    assert real_data_template[["team_home", "name"]].notna().all().all()
