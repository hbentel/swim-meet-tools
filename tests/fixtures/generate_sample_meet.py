"""Regenerates tests/fixtures/sample_meet.hy3 -- a small, fully synthetic
two-team dual meet used by the test suite. No real swimmer data anywhere.

Field positions below are the exact inverse of hytek-parser's own line
parsers (hytek_parser/hy3/line_parsers/*.py) -- see that project's source if
extending this. Run from the repo root:

    python3 tests/fixtures/generate_sample_meet.py

Covers: two teams, an individual event with 2 competitors from each team, a
swimmer with two individual events (exercises "one D3 per swimmer, not per
event"), a DQ and a no-show result (exercises place-ranking left blank), a
swimmer with a middle initial and one without, and a 4-person relay with a
squad from each team.
"""
from pathlib import Path


def build_line(total_len, *placements):
    buf = [" "] * total_len
    for value, start, length in placements:
        value = str(value)[:length].ljust(length)
        buf[start - 1:start - 1 + length] = value
    return "".join(buf)


def d1_line(meet_id, gender, last, first, nick, middle, usa_id, dob_mmddyyyy, age):
    return build_line(
        130,
        ("D1", 1, 2),
        (gender, 3, 1),
        (meet_id, 4, 5),
        (last, 9, 20),
        (first, 29, 20),
        (nick, 49, 20),
        (middle, 69, 1),
        (usa_id, 70, 14),
        (dob_mmddyyyy, 89, 8),
        (age, 97, 3),
        ("USA", 113, 3),
        ("N", 125, 1),
    )


def e1_line(meet_id, name_cols, gender, event_number, distance, stroke, age_min, age_max, course, seed_time):
    return build_line(
        130,
        ("E1", 1, 2),
        (meet_id, 4, 5),
        (name_cols, 9, 5),  # cosmetic only in real files; not read by the parser
        (gender, 14, 1),
        ("U", 15, 1),
        (distance, 16, 6),
        (stroke, 22, 1),
        (age_min, 23, 3),
        (age_max, 26, 3),
        ("0", 33, 6),
        (event_number, 39, 4),
        (course, 51, 1),
        (f"{seed_time:.2f}", 52, 8),
        (course, 60, 1),
        (f"{seed_time:.2f}", 43, 8),
    )


def e2_line(result_type, time_str, course, time_code, heat, lane, heat_place, overall_place, date_mmddyyyy):
    return build_line(
        130,
        ("E2", 1, 2),
        (result_type, 3, 1),  # F=final
        (time_str, 4, 8),
        (course, 12, 1),
        (time_code, 13, 1),  # ' '=normal, 'R'=no-show, 'Q'=DQ
        (heat, 21, 3),
        (lane, 24, 3),
        (heat_place, 27, 3),
        (overall_place, 30, 4),
        (date_mmddyyyy, 88, 8),
    )


def f1_line(team_code, relay_letter, event_gender, distance, stroke, age_min, age_max, event_number, course, seed_time):
    return build_line(
        130,
        ("F1", 1, 2),
        (team_code, 3, 5),
        (relay_letter, 8, 1),
        (event_gender, 14, 1),
        ("U", 15, 1),
        (distance, 16, 6),
        (stroke, 22, 1),
        (age_min, 23, 3),
        (age_max, 26, 3),
        ("0", 33, 6),
        (event_number, 39, 4),
        (course, 51, 1),
        (f"{seed_time:.2f}", 52, 8),
        (course, 60, 1),
        (f"{seed_time:.2f}", 43, 8),
    )


def f2_line(result_type, time_str, course, time_code, heat, lane, heat_place, overall_place, date_mmddyyyy):
    return build_line(
        130,
        ("F2", 1, 2),
        (result_type, 3, 1),
        (time_str, 4, 8),
        (course, 12, 1),
        (time_code, 13, 1),
        (heat, 21, 3),
        (lane, 24, 3),
        (heat_place, 27, 3),
        (overall_place, 30, 4),
        (date_mmddyyyy, 103, 8),
    )


def f3_line(leg_swimmers):
    """leg_swimmers: list of (meet_id, leg_number), up to 8."""
    placements = [("F3", 1, 2)]
    for i, (meet_id, leg) in enumerate(leg_swimmers):
        offset = i * 13
        placements.append((meet_id, 4 + offset, 5))
        placements.append((leg, 15 + offset, 1))
    return build_line(130, *placements)


def build():
    lines = []

    lines.append(build_line(
        130,
        ("A1", 1, 2),
        ("Results From MM to TM", 5, 25),
        ("Hy-Tek, Ltd", 30, 15),
        ("SwimTopia", 45, 10),
        ("07082026 8:45 AM", 59, 17),
        ("ExampleAquaticsLeague", 76, 53),
    ))
    lines.append(build_line(
        130,
        ("B1", 1, 2),
        ("Example Aquatics @ Sample Swim Club", 3, 45),
        ("Sample Swim Club Pool", 48, 45),
        ("07082026", 93, 8),
        ("07082026", 101, 8),
        ("0", 117, 5),
    ))
    lines.append(build_line(130, ("B2", 1, 2), ("09", 97, 2), ("Y", 99, 1)))

    # Host team AAA
    lines.append(build_line(130, ("C1", 1, 2), ("AAA", 3, 5), ("Example Aquatics", 8, 30), ("Example Aqua", 38, 16), ("XX", 54, 2)))
    lines.append(build_line(130, ("C2", 1, 2), ("100 Pool Way", 33, 30), ("Sampleton", 63, 30), ("CA", 93, 2), ("94000", 95, 10)))

    lines.append(d1_line(1, "F", "Host", "Ava", "Ava", "Q", "07152016AVAQHOST", "07152016", 9))
    lines.append(e1_line(1, "HostF", "F", "10", 25, "A", 9, 10, "Y", 20.00))
    lines.append(e2_line("F", "19.55", "Y", " ", 1, 3, 1, 1, "07082026"))
    lines.append(e1_line(1, "HostF", "F", "11", 25, "D", 9, 10, "Y", 30.00))
    lines.append(e2_line("F", "28.10", "Y", " ", 1, 4, 2, 2, "07082026"))

    lines.append(d1_line(2, "M", "Host", "Ben", "Ben", "", "08202015BEN*HOST", "08202015", 10))
    lines.append(e1_line(2, "HostB", "M", "12", 25, "A", 9, 10, "Y", 22.00))
    lines.append(e2_line("F", "0.00", "Y", "Q", 1, 2, 0, 0, "07082026"))

    lines.append(d1_line(3, "M", "Host", "Cam", "Cam", "", "01012016CAM*HOST", "01012016", 9))
    lines.append(e1_line(3, "HostC", "M", "12", 25, "A", 9, 10, "Y", 0.00))
    lines.append(e2_line("F", "0.00", "Y", "R", 1, 5, 0, 0, "07082026"))

    relay_host = [
        (4, "F", "Rally", "Uno", "01012017UNOFRALL", "07012017"),
        (5, "F", "Rally", "Duo", "02022017DUOFRALL", "02022017"),
        (6, "F", "Rally", "Trio", "03032017TRIFRALL", "03032017"),
        (7, "F", "Rally", "Quad", "04042017QUAFRALL", "04042017"),
    ]
    for meet_id, gender, last, first, usa_id, dob in relay_host:
        lines.append(d1_line(meet_id, gender, last, first, first, "", usa_id, dob, 9))

    lines.append(f1_line("AAA", "A", "F", 100, "A", 9, 10, "20", "Y", 90.00))
    lines.append(f2_line("F", "88.40", "Y", " ", 1, 1, 1, 1, "07082026"))
    lines.append(f3_line([(4, 1), (5, 2), (6, 3), (7, 4)]))

    # Away team BBB
    lines.append(build_line(130, ("C1", 1, 2), ("BBB", 3, 5), ("Sample Swim Club", 8, 30), ("Sample Swim", 38, 16), ("XX", 54, 2)))
    lines.append(build_line(130, ("C2", 1, 2), ("200 Lane Ln", 33, 30), ("Otherville", 63, 30), ("CA", 93, 2), ("94001", 95, 10)))

    lines.append(d1_line(101, "F", "Vissy", "Tori", "Tori", "M", "05052016TORMVISS", "05052016", 9))
    lines.append(e1_line(101, "VissyF", "F", "10", 25, "A", 9, 10, "Y", 21.00))
    lines.append(e2_line("F", "20.75", "Y", " ", 1, 5, 2, 3, "07082026"))

    lines.append(d1_line(102, "M", "Vissy", "Sam", "Sam", "", "06062015SAM*VISS", "06062015", 10))
    lines.append(e1_line(102, "VissyS", "M", "12", 25, "A", 9, 10, "Y", 21.50))
    lines.append(e2_line("F", "20.95", "Y", " ", 1, 6, 1, 1, "07082026"))

    relay_away = [
        (103, "F", "Away", "One", "01012017ONEFAWAY", "07012017"),
        (104, "F", "Away", "Two", "02022017TWOFAWAY", "02022017"),
        (105, "F", "Away", "Tre", "03032017TREFAWAY", "03032017"),
        (106, "F", "Away", "Fore", "04042017FORFAWAY", "04042017"),
    ]
    for meet_id, gender, last, first, usa_id, dob in relay_away:
        lines.append(d1_line(meet_id, gender, last, first, first, "", usa_id, dob, 9))

    lines.append(f1_line("BBB", "A", "F", 100, "A", 9, 10, "20", "Y", 95.00))
    lines.append(f2_line("F", "91.20", "Y", " ", 1, 2, 2, 2, "07082026"))
    lines.append(f3_line([(103, 1), (104, 2), (105, 3), (106, 4)]))

    lines.append("Z0")
    return lines


if __name__ == "__main__":
    lines = build()
    out_path = Path(__file__).parent / "sample_meet.hy3"
    # newline="" is required here: the joined string already contains the
    # \r\n record separators the SDIF/HY3 spec expects, so translation must
    # be disabled or Python doubles it into \r\r\n.
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        f.write("\r\n".join(lines))
    print(f"Wrote {len(lines)} lines to {out_path}")
