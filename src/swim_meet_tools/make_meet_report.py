#!/usr/bin/env python3
"""Generate a Meet-Manager-style results PDF from a .hy3 file: both teams,
one ranked table per event (fastest to slowest, no heat breakdown), 3-column
dense page layout. Optionally classifies each result (e.g. Gold/Silver/
Bronze, or B/BB/A/AA -- whatever tiers your league uses) against a time
standards JSON file -- see time_standards.py and examples/ for the format.

Usage:
    python3 make_meet_report.py INPUT.hy3 [-o OUTPUT.pdf] [-t "Meet Title"] [--standards STANDARDS.json]

Example:
    python3 make_meet_report.py "Results 2026-07-08 Home vs Away.hy3" --standards examples/ompa_2026_scy_standards.json
"""
from __future__ import annotations

import argparse
import datetime
from pathlib import Path

import hytek_parser
from hytek_parser.hy3.enums import Stroke as HyStroke, Gender as HyGender, WithTimeTimeCode

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.platypus import BaseDocTemplate, PageTemplate, Frame, Table, TableStyle, Paragraph
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

from swim_meet_tools.time_standards import TimeStandards

STROKE_NAMES = {
    HyStroke.FREESTYLE: "Freestyle",
    HyStroke.BACKSTROKE: "Backstroke",
    HyStroke.BREASTSTROKE: "Breaststroke",
    HyStroke.BUTTERFLY: "Butterfly",
    HyStroke.MEDLEY: "IM",
}
# Keys a standards JSON file's "standards" object must use for each stroke
# (relays are keyed separately since they publish their own cutoffs).
STANDARDS_KEY = {
    HyStroke.FREESTYLE: "FREESTYLE",
    HyStroke.BACKSTROKE: "BACKSTROKE",
    HyStroke.BREASTSTROKE: "BREASTSTROKE",
    HyStroke.BUTTERFLY: "BUTTERFLY",
    HyStroke.MEDLEY: "MEDLEY",
}
GENDER_LABEL = {HyGender.FEMALE: "Girls", HyGender.MALE: "Boys", HyGender.UNKNOWN: "Mixed"}
GENDER_KEY = {HyGender.FEMALE: "F", HyGender.MALE: "M"}

FONT = "Helvetica"
FONT_BOLD = "Helvetica-Bold"


def read_hy3_text(src_path: Path) -> str:
    """Handle SwimTopia's occasional CP1252 encoding (e.g. accented names)
    that breaks a strict UTF-8 decode."""
    data = src_path.read_bytes()
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252")


def fmt_time(seconds):
    if seconds is None:
        return "—"
    m = int(seconds // 60)
    s = seconds - 60 * m
    if m:
        return f"{m}:{s:05.2f}"
    return f"{s:.2f}"


def event_title(event):
    gender = GENDER_LABEL.get(event.gender, "Mixed")
    age = "6 & Under" if event.age_min == 0 else f"{event.age_min}-{event.age_max}"
    if event.relay:
        kind = "Free Relay" if event.stroke == HyStroke.FREESTYLE else "Medley Relay"
        return f"#{event.number} {gender} {age} {event.distance}Y {kind}"
    stroke = STROKE_NAMES.get(event.stroke, event.stroke.name.title())
    return f"#{event.number} {gender} {age} {event.distance}Y {stroke}"


def result_key(entry):
    code = entry.finals_time_code
    if code == WithTimeTimeCode.NORMAL and entry.finals_time and entry.finals_time > 0:
        return (0, entry.finals_time)
    return (1, entry.seed_time or 9999)


def status_text(entry):
    code = entry.finals_time_code
    return {
        WithTimeTimeCode.NO_SHOW: "NS",
        WithTimeTimeCode.SCRATCH: "SCR",
        WithTimeTimeCode.DISQUALIFICATION: "DQ",
        WithTimeTimeCode.DID_NOT_FINISH: "DNF",
        WithTimeTimeCode.FALSE_START: "DQ",
    }.get(code, "—")


def is_finished(entry):
    return bool(entry.finals_time_code == WithTimeTimeCode.NORMAL and entry.finals_time and entry.finals_time > 0)


def time_cell(seconds, tier):
    text = fmt_time(seconds)
    return f"{text} {tier.upper()[:4]}" if tier else text


# ---- styles -------------------------------------------------------------

styles = getSampleStyleSheet()
event_title_style = ParagraphStyle(
    "EventTitle", parent=styles["Normal"], fontName=FONT_BOLD, fontSize=8.3, spaceBefore=7, spaceAfter=1,
)
std_line_style = ParagraphStyle(
    "StdLine", parent=styles["Normal"], fontName=FONT, fontSize=6.6, leading=7.8, spaceAfter=2,
)
name_cell_style = ParagraphStyle("NameCell", parent=styles["Normal"], fontName=FONT, fontSize=6.8, leading=8)


def standards_paragraph(standards: TimeStandards | None, std_key, sex_key, event):
    if not standards or not std_key or not sex_key:
        return None
    row = standards.cutoffs(std_key, sex_key, event.age_min, event.age_max)
    if row is None:
        return None
    lines = [f"{fmt_time(row[tier])} {tier.upper()[:4]}" for tier in standards.tiers if row.get(tier) is not None]
    return Paragraph("<br/>".join(lines), std_line_style) if lines else None


def build_individual_flowables(event, standards: TimeStandards | None):
    entries = sorted(event.entries, key=result_key)
    n_finished = sum(1 for e in event.entries if is_finished(e))
    stroke_key = STANDARDS_KEY.get(event.stroke)
    sex_key = GENDER_KEY.get(event.gender)

    rows = []
    place = 0
    for i, entry in enumerate(entries):
        sw = list(entry.swimmers.values())[0]
        if i < n_finished:
            place += 1
            tier = standards.classify(stroke_key, sex_key, event.age_min, event.age_max, entry.finals_time) \
                if standards and stroke_key and sex_key else None
            rows.append([str(place), f"{sw.last_name}, {sw.first_name}", str(sw.age), sw.team_code, time_cell(entry.finals_time, tier)])
        else:
            rows.append(["---", f"{sw.last_name}, {sw.first_name}", str(sw.age), sw.team_code, status_text(entry)])

    header = ["Pl", "Name", "Age", "Team", "Finals Time"]
    col_widths = [0.17 * inch, 1.05 * inch, 0.2 * inch, 0.3 * inch, 0.72 * inch]
    t = Table([header] + rows, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 6.8),
        ("FONTNAME", (0, 0), (-1, 0), FONT_BOLD),
        ("LINEABOVE", (0, 0), (-1, 0), 0.6, colors.black),
        ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.black),
        ("LINEBELOW", (0, -1), (-1, -1), 0.6, colors.black),
        ("TOPPADDING", (0, 0), (-1, -1), 1),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
        ("ALIGN", (0, 0), (0, -1), "RIGHT"),
        ("ALIGN", (2, 0), (2, -1), "CENTER"),
        ("ALIGN", (4, 0), (4, -1), "RIGHT"),
    ]))
    return [t]


def build_relay_flowables(event, standards: TimeStandards | None):
    entries = sorted(event.entries, key=result_key)
    n_finished = sum(1 for e in event.entries if is_finished(e))
    stroke_key = "MEDLEY_RELAY" if event.stroke == HyStroke.MEDLEY else "FREE_RELAY"
    sex_key = GENDER_KEY.get(event.gender)

    header = ["Pl", "Team", "Rly", "Finals Time"]
    col_widths = [0.17 * inch, 0.45 * inch, 0.25 * inch, 0.85 * inch]

    table_rows = [header]
    name_row_indices = []
    place = 0
    for i, entry in enumerate(entries):
        if i < n_finished:
            place += 1
            tier = standards.classify(stroke_key, sex_key, event.age_min, event.age_max, entry.finals_time) \
                if standards and sex_key else None
            time_str = time_cell(entry.finals_time, tier)
            place_str = str(place)
        else:
            place_str = "---"
            time_str = status_text(entry)
        table_rows.append([place_str, entry.relay_swim_team_code or "", entry.relay_team_id or "", time_str])

        legs = sorted(entry.swimmers.items())
        pairs = []
        for a in range(0, len(legs), 2):
            pair = legs[a:a + 2]
            pairs.append("    ".join(f"{s.first_name} {s.last_name[0]}. {s.age}" for _, s in pair))
        name_row_indices.append(len(table_rows))
        table_rows.append(["", Paragraph("<br/>".join(pairs), name_cell_style), "", ""])

    t = Table(table_rows, colWidths=col_widths, repeatRows=1)
    style = [
        ("FONTSIZE", (0, 0), (-1, -1), 6.8),
        ("FONTNAME", (0, 0), (-1, 0), FONT_BOLD),
        ("LINEABOVE", (0, 0), (-1, 0), 0.6, colors.black),
        ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.black),
        ("LINEBELOW", (0, -1), (-1, -1), 0.6, colors.black),
        ("TOPPADDING", (0, 0), (-1, -1), 1),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
        ("ALIGN", (0, 0), (0, -1), "RIGHT"),
        ("ALIGN", (3, 0), (3, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]
    for idx in name_row_indices:
        style.append(("SPAN", (1, idx), (3, idx)))
        style.append(("TOPPADDING", (0, idx), (-1, idx), 0))
        style.append(("BOTTOMPADDING", (0, idx), (-1, idx), 3))
    t.setStyle(TableStyle(style))
    return [t]


def make_header_footer(meet_title, subtitle, generated_at):
    def _draw(canvas, doc):
        canvas.saveState()
        canvas.setFont(FONT_BOLD, 9)
        canvas.drawCentredString(letter[0] / 2, letter[1] - 0.35 * inch, meet_title)
        canvas.setFont(FONT, 8)
        canvas.drawCentredString(letter[0] / 2, letter[1] - 0.5 * inch, subtitle)
        canvas.setFont(FONT, 7)
        canvas.drawString(0.4 * inch, letter[1] - 0.3 * inch, generated_at)
        canvas.drawRightString(letter[0] - 0.4 * inch, letter[1] - 0.3 * inch, f"Page {doc.page}")
        canvas.restoreState()
    return _draw


def build_pdf(meet, out_path: Path, meet_title: str, standards: TimeStandards | None = None):
    subtitle_parts = [
        f"Results — {meet.start_date.strftime('%B %d, %Y')}",
        f"Teams: {', '.join(sorted(meet.teams.keys()))}",
    ]
    if standards:
        subtitle_parts.append(f"Standard = {standards.name}")
    subtitle = " — ".join(subtitle_parts)
    generated_at = f"Generated {datetime.date.today().strftime('%Y-%m-%d')}"

    margin = 0.4 * inch
    gutter = 0.18 * inch
    top_margin = 0.75 * inch
    n_cols = 3
    col_width = (letter[0] - 2 * margin - (n_cols - 1) * gutter) / n_cols
    frame_height = letter[1] - top_margin - margin

    frames = [
        Frame(
            margin + i * (col_width + gutter), margin, col_width, frame_height,
            id=f"col{i}", leftPadding=0, rightPadding=6, topPadding=0, bottomPadding=0,
        )
        for i in range(n_cols)
    ]

    doc = BaseDocTemplate(
        str(out_path), pagesize=letter,
        pageTemplates=[PageTemplate(id="main", frames=frames, onPage=make_header_footer(meet_title, subtitle, generated_at))],
    )

    story = []
    for event in sorted(meet.events.values(), key=lambda e: int(e.number)):
        story.append(Paragraph(event_title(event), event_title_style))

        stroke_key = ("MEDLEY_RELAY" if event.stroke == HyStroke.MEDLEY else "FREE_RELAY") if event.relay else STANDARDS_KEY.get(event.stroke)
        sex_key = GENDER_KEY.get(event.gender)
        std_para = standards_paragraph(standards, stroke_key, sex_key, event)
        if std_para:
            story.append(std_para)

        story.extend(
            build_relay_flowables(event, standards) if event.relay else build_individual_flowables(event, standards)
        )

    doc.build(story)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("hy3_file", type=Path, help="Source .hy3 results file (both teams)")
    parser.add_argument("-o", "--output", type=Path, help="Output PDF path (default: <input name>_Results.pdf)")
    parser.add_argument("-t", "--title", help="Meet title for the report header (default: derived from the file)")
    parser.add_argument(
        "--standards", type=Path,
        help="Optional time-standards JSON file (see time_standards.py / examples/) "
             "to classify each result (Gold/Silver/Bronze, etc). Omit to skip classification.",
    )
    args = parser.parse_args()

    if not args.hy3_file.exists():
        raise SystemExit(f"Input file not found: {args.hy3_file}")

    text = read_hy3_text(args.hy3_file)
    tmp_path = args.hy3_file.with_suffix(".hy3.utf8tmp")
    tmp_path.write_text(text, encoding="utf-8", newline="")
    try:
        parsed = hytek_parser.parse_hy3(str(tmp_path))
    finally:
        tmp_path.unlink(missing_ok=True)
    meet = parsed.meet

    standards = TimeStandards.from_json(args.standards) if args.standards else None

    out_path = args.output or args.hy3_file.with_name(args.hy3_file.stem + "_Results.pdf")
    title = args.title or f"{meet.name} — {meet.start_date}"

    print(f"Meet: {meet.name} ({meet.start_date}); teams: {', '.join(sorted(meet.teams.keys()))}; {len(meet.events)} events")
    build_pdf(meet, out_path, title, standards)
    print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
