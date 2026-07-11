from pathlib import Path

import pytest
import hytek_parser
import sdif.models as sm
from sdif.records import decode_records

from swim_meet_tools import hy3_to_sd3 as tool

FIXTURE = Path(__file__).parent / "fixtures" / "sample_meet.hy3"


@pytest.fixture
def meet():
    return hytek_parser.parse_hy3(str(FIXTURE)).meet


def test_fixture_has_expected_shape(meet):
    assert set(meet.teams.keys()) == {"AAA", "BBB"}
    assert len(meet.teams["AAA"].swimmers) == 7
    assert len(meet.teams["BBB"].swimmers) == 6
    assert len(meet.events) == 4


def test_convert_writes_verified_sd3(tmp_path):
    out_path = tmp_path / "out.sd3"
    ok = tool.convert(FIXTURE, "AAA", "XX", out_path)
    assert ok is True
    assert out_path.exists()


def test_convert_unknown_team_raises(tmp_path):
    with pytest.raises(tool.TeamNotFoundError):
        tool.convert(FIXTURE, "ZZZ", "XX", tmp_path / "out.sd3")


def test_convert_missing_file_raises(tmp_path):
    with pytest.raises(tool.Hy3NotFoundError):
        tool.convert(tmp_path / "does_not_exist.hy3", "AAA", "XX", tmp_path / "out.sd3")


def test_output_uses_clean_crlf_not_doubled(tmp_path):
    out_path = tmp_path / "out.sd3"
    tool.convert(FIXTURE, "AAA", "XX", out_path)
    data = out_path.read_bytes()
    assert b"\r\r\n" not in data


def test_team_code_is_league_plus_team(tmp_path):
    out_path = tmp_path / "out.sd3"
    tool.convert(FIXTURE, "AAA", "XX", out_path)
    with open(out_path, encoding="utf-8", newline="") as f:
        records = list(decode_records(f.read().split("\r\n")))
    team = next(r for r in records if isinstance(r, sm.TeamId))
    assert team.team_code == "XXAAA"


def test_d3_emitted_once_per_swimmer_not_per_event(tmp_path):
    # Ava Host swims 2 individual events in the fixture; she must get exactly
    # one D3 (IndividualInfo) record, not two.
    out_path = tmp_path / "out.sd3"
    tool.convert(FIXTURE, "AAA", "XX", out_path)
    with open(out_path, encoding="utf-8", newline="") as f:
        records = list(decode_records(f.read().split("\r\n")))
    d0s = [r for r in records if isinstance(r, sm.IndividualEvent)]
    d3s = [r for r in records if isinstance(r, sm.IndividualInfo)]
    ava_d0s = [r for r in d0s if r.name.startswith("Host, Ava")]
    assert len(ava_d0s) == 2
    assert len(d3s) == 3  # Ava, Ben, Cam -- one each, not one per event


def test_dq_and_no_show_get_blank_place_not_zero(tmp_path):
    out_path = tmp_path / "out.sd3"
    tool.convert(FIXTURE, "AAA", "XX", out_path)
    with open(out_path, encoding="utf-8", newline="") as f:
        records = list(decode_records(f.read().split("\r\n")))
    d0s = [r for r in records if isinstance(r, sm.IndividualEvent)]
    ben = next(r for r in d0s if r.name.startswith("Host, Ben"))
    cam = next(r for r in d0s if r.name.startswith("Host, Cam"))
    assert ben.finals_place_ranking is None
    assert cam.finals_place_ranking is None


def test_middle_initial_included_when_present(tmp_path):
    out_path = tmp_path / "out.sd3"
    tool.convert(FIXTURE, "AAA", "XX", out_path)
    with open(out_path, encoding="utf-8", newline="") as f:
        records = list(decode_records(f.read().split("\r\n")))
    d0s = [r for r in records if isinstance(r, sm.IndividualEvent)]
    ava = next(r for r in d0s if r.name.startswith("Host, Ava"))
    ben = next(r for r in d0s if r.name.startswith("Host, Ben"))
    assert ava.name == "Host, Ava Q"
    assert ben.name == "Host, Ben"  # no middle initial on file


def test_relay_only_includes_own_teams_squad(tmp_path):
    out_path = tmp_path / "out.sd3"
    tool.convert(FIXTURE, "AAA", "XX", out_path)
    with open(out_path, encoding="utf-8", newline="") as f:
        records = list(decode_records(f.read().split("\r\n")))
    e0s = [r for r in records if isinstance(r, sm.RelayEvent)]
    f0s = [r for r in records if isinstance(r, sm.RelayName)]
    assert len(e0s) == 1
    assert len(f0s) == 4
    assert all(r.swimmer_name.startswith("Rally,") for r in f0s)


def test_age_field_is_zero_padded(tmp_path):
    # Regression test for the sdif library's own bug: its generic encoder
    # strips leading zeros from numeric-looking alpha fields.
    out_path = tmp_path / "out.sd3"
    tool.convert(FIXTURE, "AAA", "XX", out_path)
    with open(out_path, encoding="utf-8", newline="") as f:
        records = list(decode_records(f.read().split("\r\n")))
    d0s = [r for r in records if isinstance(r, sm.IndividualEvent)]
    assert all(len(r.event_age) == 4 for r in d0s)
    assert all(r.event_age == "0910" for r in d0s)
