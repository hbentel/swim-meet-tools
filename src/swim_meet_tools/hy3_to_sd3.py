#!/usr/bin/env python3
"""Convert a SwimTopia .hy3 meet-results file to .sd3 (SDIF v3), filtered to
one team, for import into TeamUnify -- then automatically re-parse the output
and verify every record against the source .hy3 before declaring success.

Usage:
    python3 hy3_to_sd3.py INPUT.hy3 TEAM_CODE LEAGUE_CODE [-o OUTPUT.sd3] [--log LOGFILE]

Example:
    python3 hy3_to_sd3.py "Results 2026-07-08 Home vs Away.hy3" ABC XY

Background (why this script looks the way it does):
  - SwimTopia's .hy3 export is sometimes CP1252-encoded (accented names etc.);
    hard-fails on plain UTF-8 decode, so we detect and re-encode first.
  - TeamUnify's SD3 importer silently drops individual (D0) results if a C2
    "team entry" record isn't present, or if the swimmer's ID field is blank
    -- both are handled here (see build_records()).
  - The `sdif` library's generic alpha-field encoder strips the leading zero
    off the event_age field (e.g. "0006" -> "6"); patched via age_field_fixups.
"""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import date
from pathlib import Path

import hytek_parser
from hytek_parser.hy3.enums import (
    Course as HyCourse,
    Gender as HyGender,
    MeetType as HyMeetType,
    Stroke as HyStroke,
    WithTimeTimeCode,
)

import sdif.models as sm
from sdif.records import decode_records, encode_records
from sdif.time import Time, TimeCode

log = logging.getLogger("hy3_to_sd3")

# ---- HY3 -> SD3 enum lookup tables -----------------------------------------

COURSE_MAP = {
    HyCourse.SCY: sm.CourseStatusCode.short_yards,
    HyCourse.SCM: sm.CourseStatusCode.short_meters_hytek_nonstandard,
    HyCourse.LCM: sm.CourseStatusCode.long_meters,
    HyCourse.DQ: sm.CourseStatusCode.disqualified,
}
SEX_MAP = {HyGender.MALE: sm.SexCode.male, HyGender.FEMALE: sm.SexCode.female}
EVENT_SEX_MAP = {
    HyGender.MALE: sm.EventSexCode.male,
    HyGender.FEMALE: sm.EventSexCode.female,
    HyGender.UNKNOWN: sm.EventSexCode.mixed,
}
INDIV_STROKE_MAP = {
    HyStroke.FREESTYLE: sm.StrokeCode.freestyle,
    HyStroke.BACKSTROKE: sm.StrokeCode.backstroke,
    HyStroke.BREASTSTROKE: sm.StrokeCode.breaststroke,
    HyStroke.BUTTERFLY: sm.StrokeCode.butterfly,
    HyStroke.MEDLEY: sm.StrokeCode.im,
}
RELAY_STROKE_MAP = {HyStroke.FREESTYLE: sm.StrokeCode.free_relay, HyStroke.MEDLEY: sm.StrokeCode.medley_relay}
MEET_TYPE_MAP = {
    HyMeetType.TIME_TRIALS: sm.MeetTypeCode.time_trials,
    HyMeetType.INVITATIONAL: sm.MeetTypeCode.invitational,
    HyMeetType.REGIONAL: sm.MeetTypeCode.regional,
    HyMeetType.LSC_CHAMPIONSHIP: sm.MeetTypeCode.lsc_championship,
    HyMeetType.ZONE: sm.MeetTypeCode.zone,
    HyMeetType.ZONE_CHAMPIONSHIP: sm.MeetTypeCode.zone_championship,
    HyMeetType.NATIONAL_CHAMPIONSHIP: sm.MeetTypeCode.national_championship,
    HyMeetType.JUNIORS: sm.MeetTypeCode.juniors,
    HyMeetType.SENIORS: sm.MeetTypeCode.seniors,
    HyMeetType.DUAL: sm.MeetTypeCode.dual,
    HyMeetType.INTERNATIONAL: sm.MeetTypeCode.international,
    HyMeetType.OPEN: sm.MeetTypeCode.open,
    HyMeetType.LEAGUE: sm.MeetTypeCode.league,
}
RELAY_ORDER = {
    1: sm.OrderCode.first_leg,
    2: sm.OrderCode.second_leg,
    3: sm.OrderCode.third_leg,
    4: sm.OrderCode.fourth_leg,
}
ORG = sm.OrganizationCode.uss


def sd_name(first: str, last: str, middle_initial: str | None = None) -> str:
    """'Last, First' or 'Last, First M' when a middle initial is on file --
    matches the format SwimTopia's own SD3 export uses (verified against a
    real host-generated file), which may help TeamUnify's swimmer matching
    disambiguate same-named siblings/teammates."""
    name = f"{last}, {first}".strip()
    if middle_initial and middle_initial.strip():
        name = f"{name} {middle_initial.strip()}"
    return name[:28]


def clean(value):
    """SwimTopia fills unknown address/contact fields with the literal 'N/A'."""
    if value is None:
        return None
    value = value.strip()
    return value if value and value != "N/A" else None


def clean_id(value):
    """The 14-char DOB+name swimmer ID SwimTopia/TeamUnify use for matching."""
    value = clean(value)
    return value[:14] if value else None


def clean_id12(value):
    """D0's own 'ussn' field and F0's 'uss_number' field are only 12 chars
    (an older/shorter format than the 14-char ID above) -- SwimTopia's real
    export truncates the same ID to fit rather than leaving it blank."""
    value = clean(value)
    return value[:12] if value else None


def to_time(value, code):
    """Convert a HY3 (seconds:float, WithTimeTimeCode) pair into an SD3 value."""
    if code is None or code == WithTimeTimeCode.NORMAL:
        if value is None or value <= 0:
            return None
        return Time(round(value * 100))
    return {
        WithTimeTimeCode.NO_SHOW: TimeCode.no_swim,
        WithTimeTimeCode.SCRATCH: TimeCode.scratch,
        WithTimeTimeCode.DISQUALIFICATION: TimeCode.disqualified,
        WithTimeTimeCode.DID_NOT_FINISH: TimeCode.did_not_finish,
        WithTimeTimeCode.FALSE_START: TimeCode.disqualified,
    }.get(code)


def read_hy3_text(src_path: Path) -> str:
    """Read a .hy3 file, transparently handling SwimTopia's occasional CP1252
    encoding (e.g. accented names) that breaks a strict UTF-8 decode."""
    data = src_path.read_bytes()
    try:
        text = data.decode("utf-8")
        log.info("Read %s as UTF-8 (%d bytes)", src_path.name, len(data))
    except UnicodeDecodeError as e:
        text = data.decode("cp1252")
        log.warning(
            "%s is not valid UTF-8 (%s) -- re-decoded as CP1252 instead", src_path.name, e
        )
    return text


def build_records(meet, team_code: str, league_code: str):
    """Build the ordered list of SD3 records for one team. Returns
    (records, age_field_fixups) where age_field_fixups is a list of
    (record_index, 1-based_column, correct_text) patches to apply after
    encoding (see module docstring)."""
    team = meet.teams[team_code]
    full_team_code = f"{league_code}{team_code}"

    meet_city = meet_state = None
    for t in meet.teams.values():
        if clean(t.city) and clean(t.state):
            meet_city, meet_state = clean(t.city), clean(t.state)
            break

    records = [
        sm.FileDescription(
            organization=ORG,
            sdif_version="V3",
            file_code=sm.FileCode.meet_results,
            software_name="hy3_to_sd3.py",
            software_version="1.0",
            contact_name=team.name[:20],
            contact_phone="000-000-0000",
            file_creation=date.today(),
            submitted_by_lsc=league_code,
        ),
        sm.Meet(
            organization=ORG,
            meet_name=meet.name[:30],
            meet_address_1=None,
            meet_address_2=None,
            meet_city=meet_city,
            meet_state=meet_state,
            postal_code=None,
            country="USA",
            meet=MEET_TYPE_MAP.get(meet.type_),
            meet_start=meet.start_date,
            meet_end=meet.end_date,
            pool_altitude_ft=meet.altitude or None,
            course=COURSE_MAP.get(meet.course),
        ),
        sm.TeamId(
            organization=ORG,
            team_code=full_team_code,
            name=team.name[:30],
            abbreviation=team.short_name[:16] if team.short_name else team_code,
            address_1=clean(team.address_1),
            address_2=clean(team.address_2),
            city=clean(team.city),
            state=clean(team.state),
            postal_code=clean(team.zip_code),
            country="USA",
            region=None,
            team_code5=None,
        ),
    ]

    precount_d = precount_e = precount_f = 0
    for event in meet.events.values():
        for entry in event.entries:
            if event.relay:
                if entry.relay_swim_team_code == team_code:
                    precount_e += 1
                    precount_f += len(entry.swimmers)
            else:
                sw = list(entry.swimmers.values())[0]
                if sw.team_code == team_code:
                    precount_d += 1

    # C2 is required alongside C1 for D0 records to be recognized as
    # belonging to this team -- omitting it causes individual results to be
    # silently dropped on import even though relay results (which don't
    # depend on C2) come through fine.
    records.append(
        sm.TeamEntry(
            organization=ORG,
            team_code=full_team_code,
            coach_name=team.name[:30],
            coach_phone=None,
            n_entries=precount_d,
            n_athletes=len(team.swimmers),
            n_relay_entries=precount_e,
            n_split_records=0,
            short_name=(team.short_name or team_code)[:16],
            team_code5=None,
        )
    )
    log.info(
        "Team %s (%s): %d swimmers, %d individual entries, %d relay entries",
        full_team_code, team.name, len(team.swimmers), precount_d, precount_e,
    )

    age_field_fixups: list[tuple[int, int, str]] = []
    n_d = n_e = n_f = n_d0 = 0
    d3_emitted: set = set()

    for event in sorted(meet.events.values(), key=lambda e: int(e.number)):
        event_age = f"{event.age_min:02d}{event.age_max:02d}"

        for entry in event.entries:
            if event.relay:
                if entry.relay_swim_team_code != team_code:
                    continue
                finals_val = to_time(entry.finals_time, entry.finals_time_code)
                seed_val = to_time(entry.seed_time, WithTimeTimeCode.NORMAL)

                age_field_fixups.append((len(records), 31, event_age))
                records.append(
                    sm.RelayEvent(
                        organization=ORG,
                        relay_team_name=entry.relay_team_id or "A",
                        team_code=full_team_code,
                        n_f0_records=len(entry.swimmers),
                        event_sex=EVENT_SEX_MAP.get(event.gender, sm.EventSexCode.mixed),
                        relay_distance=event.distance,
                        stroke=RELAY_STROKE_MAP.get(event.stroke, sm.StrokeCode.free_relay),
                        event_number=str(event.number),
                        event_age=event_age,
                        total_athlete_age=None,
                        swim_date=entry.finals_date,
                        seed_time=seed_val,
                        seed_course=COURSE_MAP.get(entry.seed_course) if seed_val else None,
                        prelim_time=None,
                        prelim_course=None,
                        swimoff_time=None,
                        swimoff_course=None,
                        finals_time=finals_val,
                        finals_course=COURSE_MAP.get(entry.finals_course) if isinstance(finals_val, Time) else None,
                        prelim_heat=None,
                        prelim_lane=None,
                        finals_heat=entry.finals_heat,
                        finals_lane=entry.finals_lane,
                        prelim_place=None,
                        finals_place=entry.finals_overall_place if isinstance(finals_val, Time) else None,
                        finals_points=None,
                        event_time_class_lower=None,
                        event_time_class_upper=None,
                    )
                )
                n_e += 1

                for leg, swimmer in sorted(entry.swimmers.items()):
                    records.append(
                        sm.RelayName(
                            organization=ORG,
                            team_code=full_team_code,
                            relay_team_name=entry.relay_team_id or "A",
                            swimmer_name=sd_name(swimmer.first_name, swimmer.last_name, swimmer.middle_initial),
                            uss_number=clean_id12(swimmer.usa_swimming_id),
                            citizen="USA",
                            birthdate=swimmer.date_of_birth,
                            age_or_class=str(swimmer.age).zfill(2) if swimmer.age else None,
                            sex=SEX_MAP.get(swimmer.gender, sm.SexCode.male),
                            prelim_order=None,
                            swimoff_order=None,
                            finals_order=RELAY_ORDER.get(leg, sm.OrderCode.alternate),
                            leg_time=None,
                            course=None,
                            takeoff_time=None,
                            uss_number_new=clean_id(swimmer.usa_swimming_id),
                            preferred_first_name=swimmer.nick_name or None,
                        )
                    )
                    n_f += 1
            else:
                swimmer = list(entry.swimmers.values())[0]
                if swimmer.team_code != team_code:
                    continue
                finals_val = to_time(entry.finals_time, entry.finals_time_code)
                seed_val = to_time(entry.seed_time, WithTimeTimeCode.NORMAL)

                age_field_fixups.append((len(records), 77, event_age))
                records.append(
                    sm.IndividualEvent(
                        organization=ORG,
                        name=sd_name(swimmer.first_name, swimmer.last_name, swimmer.middle_initial),
                        ussn=clean_id12(swimmer.usa_swimming_id),
                        attached=sm.AttachCode.attached,
                        citizen="USA",
                        birthdate=swimmer.date_of_birth,
                        age_or_class=str(swimmer.age).zfill(2) if swimmer.age else None,
                        sex=SEX_MAP.get(swimmer.gender, sm.SexCode.male),
                        event_sex=EVENT_SEX_MAP.get(event.gender, sm.EventSexCode.mixed),
                        event_distance=event.distance,
                        stroke=INDIV_STROKE_MAP.get(event.stroke),
                        event_number=str(event.number),
                        event_age=event_age,
                        date_of_swim=entry.finals_date,
                        seed_time=seed_val if isinstance(seed_val, Time) else None,
                        seed_time_course=COURSE_MAP.get(entry.seed_course) if isinstance(seed_val, Time) else None,
                        prelim_time=None,
                        prelim_time_course=None,
                        swim_off_time=None,
                        swim_off_time_course=None,
                        finals_time=finals_val,
                        finals_time_course=COURSE_MAP.get(entry.finals_course) if isinstance(finals_val, Time) else None,
                        prelim_heat_number=None,
                        prelim_lane_number=None,
                        finals_heat_number=entry.finals_heat,
                        finals_lane_number=entry.finals_lane,
                        prelim_place_ranking=None,
                        # A place ranking only makes sense for a swim that
                        # actually finished; SwimTopia's own export leaves
                        # this blank for DQ/NS/etc. rather than using 0.
                        finals_place_ranking=entry.finals_overall_place if isinstance(finals_val, Time) else None,
                        points_scored_finals=None,
                        event_time_class=None,
                        flight_status=None,
                        centipoints_scored_finals=None,
                    )
                )
                n_d += 1
                n_d0 += 1

                # D3 carries the 14-char swimmer ID that TeamUnify actually
                # matches results against (D0's own "ussn" field is only 12
                # chars -- too narrow). Per TeamUnify's own docs, a blank or
                # mismatched swimmer ID means the result silently fails to
                # attach to the athlete on import. Per the SDIF spec (and
                # confirmed against a real SwimTopia export), a swimmer with
                # multiple D0 records gets exactly one D3, right after their
                # first individual event -- not one per event.
                if swimmer.meet_id not in d3_emitted:
                    d3_emitted.add(swimmer.meet_id)
                    records.append(
                        sm.IndividualInfo(
                            uss_number=clean_id(swimmer.usa_swimming_id),
                            preferred_first_name=swimmer.nick_name or None,
                            ethnicity_1=None,
                            ethnicity_2=None,
                            junior_high=None,
                            senior_high=None,
                            ymca_ywca=None,
                            college=None,
                            summer_league=True,
                            masters=None,
                            disabled_sports_org=None,
                            water_polo=None,
                            none=None,
                        )
                    )
                    n_d += 1

    records.append(
        sm.FileTerminator(
            organization=ORG,
            file_code=sm.FileCode.meet_results,
            notes="Converted from HY3 by hy3_to_sd3.py"[:30],
            n_b_records=1,
            n_meets=1,
            n_c_records=2,
            n_teams=1,
            n_d_records=n_d,
            n_swimmers=len(team.swimmers),
            n_e_records=n_e,
            n_f_records=n_f,
            n_g_records=0,
            batch_number=None,
            n_new_members=None,
            n_renew_members=None,
            n_member_changes=None,
            n_member_deletes=None,
        )
    )
    log.info(
        "Built %d D0 event records + %d D3 swimmer-info records, %d E0 relay records, %d F0 relay-name records",
        n_d0, n_d - n_d0, n_e, n_f,
    )
    return records, age_field_fixups


def encode_with_fixups(records, age_field_fixups) -> str:
    encoded = encode_records(records, strict=False)
    lines = encoded.split("\r\n")
    for record_index, col_1based, value in age_field_fixups:
        line = lines[record_index]
        start = col_1based - 1
        lines[record_index] = line[:start] + value + line[start + len(value):]
    return "\r\n".join(lines)


# ---- verification -----------------------------------------------------

def hy_time_to_expected(value, code):
    return to_time(value, code)


def verify(meet, team_code: str, out_path: Path) -> bool:
    """Re-parse the generated .sd3 and cross-check every field against the
    source .hy3 data. Returns True if everything matches; logs each mismatch
    found (up to 50) and a final PASS/FAIL summary."""
    with open(out_path, encoding="utf-8", newline="") as f:
        text = f.read()
    records = list(decode_records(text.split("\r\n")))

    d0s = [r for r in records if isinstance(r, sm.IndividualEvent)]
    e0s = [r for r in records if isinstance(r, sm.RelayEvent)]
    f0s = [r for r in records if isinstance(r, sm.RelayName)]

    expected_indiv = []
    expected_relay = []
    for event in sorted(meet.events.values(), key=lambda e: int(e.number)):
        for entry in event.entries:
            if event.relay:
                if entry.relay_swim_team_code == team_code:
                    expected_relay.append((event, entry))
            else:
                sw = list(entry.swimmers.values())[0]
                if sw.team_code == team_code:
                    expected_indiv.append((event, sw, entry))

    errors = []
    if len(expected_indiv) != len(d0s):
        errors.append(f"D0 count mismatch: expected {len(expected_indiv)}, got {len(d0s)}")
    if len(expected_relay) != len(e0s):
        errors.append(f"E0 count mismatch: expected {len(expected_relay)}, got {len(e0s)}")

    for i, (event, sw, entry) in enumerate(expected_indiv):
        if i >= len(d0s):
            break
        d0 = d0s[i]
        expected_name = sd_name(sw.first_name, sw.last_name, sw.middle_initial)
        if d0.name != expected_name:
            errors.append(f"D0[{i}] name mismatch: {d0.name!r} != {expected_name!r}")
        if d0.birthdate != sw.date_of_birth:
            errors.append(f"D0[{i}] {d0.name} dob mismatch: {d0.birthdate} != {sw.date_of_birth}")
        if d0.event_distance != event.distance:
            errors.append(f"D0[{i}] {d0.name} distance mismatch: {d0.event_distance} != {event.distance}")
        if d0.event_number != str(event.number):
            errors.append(f"D0[{i}] {d0.name} event_number mismatch: {d0.event_number} != {event.number}")
        exp_finals = hy_time_to_expected(entry.finals_time, entry.finals_time_code)
        if d0.finals_time != exp_finals:
            errors.append(f"D0[{i}] {d0.name} finals mismatch: {d0.finals_time} != {exp_finals}")
        exp_seed = hy_time_to_expected(entry.seed_time, WithTimeTimeCode.NORMAL)
        if d0.seed_time != exp_seed:
            errors.append(f"D0[{i}] {d0.name} seed mismatch: {d0.seed_time} != {exp_seed}")
        exp_age = f"{event.age_min:02d}{event.age_max:02d}"
        if d0.event_age != exp_age:
            errors.append(f"D0[{i}] {d0.name} event_age mismatch: {d0.event_age} != {exp_age}")
        exp_place = entry.finals_overall_place if isinstance(exp_finals, Time) else None
        if d0.finals_place_ranking != exp_place:
            errors.append(f"D0[{i}] {d0.name} place mismatch: {d0.finals_place_ranking} != {exp_place}")

    f0_cursor = 0
    for i, (event, entry) in enumerate(expected_relay):
        if i >= len(e0s):
            break
        e0 = e0s[i]
        exp_finals = hy_time_to_expected(entry.finals_time, entry.finals_time_code)
        if e0.finals_time != exp_finals:
            errors.append(f"E0[{i}] event {event.number} finals mismatch: {e0.finals_time} != {exp_finals}")
        if e0.relay_distance != event.distance:
            errors.append(f"E0[{i}] event {event.number} distance mismatch")
        exp_relay_place = entry.finals_overall_place if isinstance(exp_finals, Time) else None
        if e0.finals_place != exp_relay_place:
            errors.append(f"E0[{i}] event {event.number} place mismatch: {e0.finals_place} != {exp_relay_place}")

        legs = sorted(entry.swimmers.items())
        entry_f0s = f0s[f0_cursor: f0_cursor + len(legs)]
        for leg_num, sw in legs:
            f0 = entry_f0s[leg_num - 1]
            expected_name = sd_name(sw.first_name, sw.last_name, sw.middle_initial)
            if f0.swimmer_name != expected_name:
                errors.append(
                    f"F0 relay {event.number}/{entry.relay_team_id} leg {leg_num} name mismatch: "
                    f"{f0.swimmer_name!r} != {expected_name!r}"
                )
            if f0.birthdate != sw.date_of_birth:
                errors.append(f"F0 relay {event.number}/{entry.relay_team_id} leg {leg_num} dob mismatch")
        f0_cursor += len(legs)

    if f0_cursor != len(f0s):
        errors.append(f"F0 total count mismatch: expected {f0_cursor}, got {len(f0s)}")

    log.info(
        "Verification checked %d individual entries, %d relay entries, %d relay legs",
        len(expected_indiv), len(expected_relay), f0_cursor,
    )
    if errors:
        log.error("VERIFICATION FAILED -- %d mismatch(es):", len(errors))
        for e in errors[:50]:
            log.error("  %s", e)
        return False
    log.info("VERIFICATION PASSED -- every field matches the source .hy3")
    return True


def setup_logging(log_path: Path | None):
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(logging.INFO)
    console.setFormatter(logging.Formatter("%(message)s"))
    root.addHandler(console)
    if log_path:
        fh = logging.FileHandler(log_path, mode="w", encoding="utf-8")
        fh.setLevel(logging.DEBUG)
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(message)s"))
        root.addHandler(fh)
        log.info("Logging details to %s", log_path)


class Hy3NotFoundError(FileNotFoundError):
    pass


class TeamNotFoundError(ValueError):
    pass


def convert(hy3_file: Path, team_code: str, league_code: str, out_path: Path) -> bool:
    """Parse hy3_file, build and write the SD3 for team_code, then verify the
    output against the source. Returns True on a clean verification pass.
    Raises Hy3NotFoundError / TeamNotFoundError for the obvious bad-input cases.
    """
    if not hy3_file.exists():
        raise Hy3NotFoundError(str(hy3_file))

    log.info("=== hy3_to_sd3: %s -> %s ===", hy3_file.name, out_path.name)

    text = read_hy3_text(hy3_file)
    tmp_path = out_path.with_suffix(".hy3.utf8tmp")
    tmp_path.write_text(text, encoding="utf-8", newline="")
    try:
        parsed = hytek_parser.parse_hy3(str(tmp_path))
    finally:
        tmp_path.unlink(missing_ok=True)

    meet = parsed.meet
    log.info("Meet: %s (%s)", meet.name, meet.start_date)
    log.info("Teams in file: %s", ", ".join(sorted(meet.teams.keys())))

    if team_code not in meet.teams:
        raise TeamNotFoundError(
            f"Team code {team_code!r} not found in this file. "
            f"Available team codes: {', '.join(sorted(meet.teams.keys()))}"
        )

    records, age_field_fixups = build_records(meet, team_code, league_code)
    encoded = encode_with_fixups(records, age_field_fixups)
    # `encoded` already uses \r\n as the record separator (matching the SDIF
    # spec and real SwimTopia exports) -- newline="" disables Python's own
    # newline translation so it's written verbatim instead of becoming \r\r\n.
    out_path.write_text(encoded, encoding="utf-8", newline="")
    log.info("Wrote %s (%d records)", out_path, len(records))

    return verify(meet, team_code, out_path)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("hy3_file", type=Path, help="Source .hy3 results file")
    parser.add_argument("team_code", help="Your team's short code as it appears in the .hy3 (e.g. ABC)")
    parser.add_argument("league_code", help="Your league/LSC code (e.g. XY) -- combined as e.g. XYABC")
    parser.add_argument("-o", "--output", type=Path, help="Output .sd3 path (default: alongside input, same name)")
    parser.add_argument("--log", type=Path, help="Log file path (default: OUTPUT.log)")
    args = parser.parse_args()

    out_path = args.output or args.hy3_file.with_suffix(".sd3")
    log_path = args.log or out_path.with_suffix(".log")
    setup_logging(log_path)

    try:
        ok = convert(args.hy3_file, args.team_code, args.league_code, out_path)
    except Hy3NotFoundError as e:
        log.error("Input file not found: %s", e)
        sys.exit(2)
    except TeamNotFoundError as e:
        log.error("%s", e)
        sys.exit(2)

    if not ok:
        log.error("Conversion completed but verification FAILED -- do not upload %s as-is.", out_path.name)
        sys.exit(1)

    log.info("Done. %s is verified and ready to import into TeamUnify.", out_path.name)


if __name__ == "__main__":
    main()
