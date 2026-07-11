"""Load and query a swim league's time-standards table (e.g. Bronze/Silver/
Gold, or B/BB/A/AA, or whatever tiers a league uses) from a JSON file, for
classifying results in the generated PDF report.

This module has no built-in standards of its own -- see examples/ for a
real one (OMPA's) to use as a template for your own league.

JSON shape:
{
  "name": "Human-readable label, e.g. 'OMPA 2026 SCY'",
  "tiers": ["gold", "silver", "bronze"],   // fastest-to-slowest, any names/count
  "standards": {
    "FREESTYLE": {
      "F": {"15-18": {"gold": "59.98", "silver": "1:08.00", "bronze": "1:12.00"}, ...},
      "M": {...}
    },
    "BACKSTROKE": {...}, "BREASTSTROKE": {...}, "BUTTERFLY": {...}, "MEDLEY": {...},
    "FREE_RELAY": {...}, "MEDLEY_RELAY": {...}
  }
}
Age brackets are "min-max" strings (e.g. "0-6" for 6-and-under). Any tier
value may be omitted/null if that tier isn't published for that cell (e.g.
relays commonly publish only a top tier).
"""
from __future__ import annotations

import json
from pathlib import Path


def _parse_time(s):
    if s is None:
        return None
    s = str(s).rstrip("*")  # some leagues mark "changed since last year" with *
    if ":" in s:
        m, sec = s.split(":")
        return int(m) * 60 + float(sec)
    return float(s)


def _parse_age_bracket(key: str) -> tuple[int, int]:
    lo, hi = key.split("-")
    return int(lo), int(hi)


class TimeStandards:
    """Parsed, queryable time-standards table."""

    def __init__(self, name: str, tiers: list[str], table: dict):
        self.name = name
        self.tiers = tiers  # fastest-to-slowest order, e.g. ["gold", "silver", "bronze"]
        self._table = table  # table[stroke][sex][(age_min, age_max)] = {tier: seconds|None}

    @classmethod
    def from_json(cls, path: str | Path) -> "TimeStandards":
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)

        tiers = raw.get("tiers", ["gold", "silver", "bronze"])
        table: dict = {}
        for stroke, by_sex in raw.get("standards", {}).items():
            table[stroke] = {}
            for sex, by_age in by_sex.items():
                table[stroke][sex] = {}
                for age_key, tier_values in by_age.items():
                    bracket = _parse_age_bracket(age_key)
                    table[stroke][sex][bracket] = {
                        tier: _parse_time(tier_values.get(tier)) for tier in tiers
                    }
        return cls(raw.get("name", path.__str__() if isinstance(path, Path) else str(path)), tiers, table)

    def cutoffs(self, stroke: str, sex: str, age_min: int, age_max: int) -> dict | None:
        """Return {tier: seconds|None, ...} for this stroke/sex/age bracket, or None."""
        return self._table.get(stroke, {}).get(sex, {}).get((age_min, age_max))

    def classify(self, stroke: str, sex: str, age_min: int, age_max: int, time_seconds: float) -> str | None:
        """Return the fastest tier name the given time qualifies for, or None."""
        row = self.cutoffs(stroke, sex, age_min, age_max)
        if row is None or time_seconds is None:
            return None
        for tier in self.tiers:
            cutoff = row.get(tier)
            if cutoff is not None and time_seconds <= cutoff:
                return tier
        return None
