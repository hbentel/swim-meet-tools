from pathlib import Path

import hytek_parser

from swim_meet_tools import make_meet_report as report
from swim_meet_tools.time_standards import TimeStandards

FIXTURE = Path(__file__).parent / "fixtures" / "sample_meet.hy3"
EXAMPLES = Path(__file__).parent.parent / "examples"


def test_build_pdf_without_standards(tmp_path):
    meet = hytek_parser.parse_hy3(str(FIXTURE)).meet
    out_path = tmp_path / "out.pdf"
    report.build_pdf(meet, out_path, "Test Meet")
    assert out_path.exists()
    assert out_path.stat().st_size > 0


def test_build_pdf_with_standards(tmp_path):
    meet = hytek_parser.parse_hy3(str(FIXTURE)).meet
    standards = TimeStandards.from_json(EXAMPLES / "ompa_2026_scy_standards.json")
    out_path = tmp_path / "out.pdf"
    report.build_pdf(meet, out_path, "Test Meet", standards)
    assert out_path.exists()
    assert out_path.stat().st_size > 0


def test_event_title_formats_relay_and_individual():
    meet = hytek_parser.parse_hy3(str(FIXTURE)).meet
    titles = {report.event_title(e) for e in meet.events.values()}
    assert "#10 Girls 9-10 25Y Freestyle" in titles
    assert "#20 Girls 9-10 100Y Free Relay" in titles


def test_status_text_for_dq_and_no_show():
    meet = hytek_parser.parse_hy3(str(FIXTURE)).meet
    event_12 = next(e for e in meet.events.values() if e.number == "12")
    statuses = {}
    for entry in event_12.entries:
        sw = list(entry.swimmers.values())[0]
        statuses[sw.first_name] = report.status_text(entry)
    assert statuses["Ben"] == "DQ"
    assert statuses["Cam"] == "NS"
