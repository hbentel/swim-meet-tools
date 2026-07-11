from pathlib import Path

import pytest

from swim_meet_tools.time_standards import TimeStandards

FIXTURES = Path(__file__).parent
EXAMPLES = Path(__file__).parent.parent / "examples"


@pytest.fixture
def ompa():
    return TimeStandards.from_json(EXAMPLES / "ompa_2026_scy_standards.json")


def test_gold_cutoff_beaten(ompa):
    # 100Y IM, girls 9-10, gold cutoff is 1:25.90 (85.90s); 83.35s should be Gold.
    assert ompa.classify("MEDLEY", "F", 9, 10, 83.35) == "gold"


def test_silver_tier(ompa):
    # 50Y free, girls 11-12: bronze 36.00 / silver 33.00 / gold 29.49.
    assert ompa.classify("FREESTYLE", "F", 11, 12, 29.84) == "silver"


def test_no_tier_when_slower_than_bronze(ompa):
    # 25Y back, girls 7-8: bronze cutoff 27.50; 30.83 is slower than bronze.
    assert ompa.classify("BACKSTROKE", "F", 7, 8, 30.83) is None


def test_unknown_age_bracket_returns_none(ompa):
    assert ompa.classify("FREESTYLE", "F", 99, 100, 20.0) is None


def test_relay_only_publishes_gold_tier(ompa):
    cutoffs = ompa.cutoffs("FREE_RELAY", "F", 9, 10)
    assert cutoffs["gold"] is not None
    assert cutoffs["silver"] is None
    assert cutoffs["bronze"] is None


def test_cutoffs_returns_none_for_missing_cell(ompa):
    assert ompa.cutoffs("MEDLEY", "F", 0, 6) is None  # IM not offered 6-and-under
