"""Matches free text to roads and locations in the graph.

Names come from the graph itself, so imported networks resolve too. Ambiguous text is
reported as unresolved with candidates. It is never silently mapped to a best guess.
"""

import difflib
import re
from dataclasses import dataclass, field

from backend.graph import run_query

# Spellings and landmarks that the graph's own names do not cover. Ignored if the id is absent.
EXTRA_ALIASES = {
    "syabru": "loc_syabrubesi",
    "syabrubeshi": "loc_syabrubesi",
    "syafrubesi": "loc_syabrubesi",
    "bridhim": "loc_briddhim",
    "kalika": "loc_kalikasthan",
    "trisuli": "loc_bidur",
    "rasuwa hospital": "loc_dhunche",
}

# Words inside place names that do not identify the place by themselves.
GENERIC_WORDS = frozenset(
    {
        "bazaar",
        "bazar",
        "border",
        "bridge",
        "camp",
        "centre",
        "center",
        "clinic",
        "confluence",
        "district",
        "east",
        "facility",
        "forward",
        "health",
        "highway",
        "hospital",
        "medical",
        "north",
        "outpost",
        "post",
        "river",
        "road",
        "settlement",
        "south",
        "station",
        "town",
        "trail",
        "village",
        "west",
    }
)

MIN_ALIAS_LENGTH = 4
FUZZY_CUTOFF = 0.82
MAX_CANDIDATES = 6


@dataclass(frozen=True)
class Match:
    """A resolved entity, or an unresolved one (``id`` is None) with suggestions."""

    id: str | None
    name: str | None = None
    candidates: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class RoadName:
    id: str
    name: str
    ends: frozenset[str]


class Catalog:
    """The names of every location and road, indexed for text matching."""

    def __init__(self, locations: list[tuple[str, str]], roads: list[tuple[str, str, str, str]]) -> None:
        self.location_names = dict(locations)
        self.roads = {row[0]: RoadName(row[0], row[1], frozenset(row[2:])) for row in roads}
        self._aliases = self._build_aliases()

    @classmethod
    def load(cls) -> "Catalog":
        locations = run_query("MATCH (l:Location) RETURN l.id, l.name ORDER BY l.name")
        roads = run_query("MATCH (r:RoadSegment) RETURN r.id, r.name, r.u, r.v ORDER BY r.name")
        return cls([(row[0], row[1]) for row in locations], [(r[0], r[1], r[2], r[3]) for r in roads])

    def _build_aliases(self) -> dict[str, str]:
        owners: dict[str, set[str]] = {}
        for location_id, name in self.location_names.items():
            words = {
                word
                for word in re.split(r"[\s/,–-]+", name.lower())
                if len(word) >= MIN_ALIAS_LENGTH and word not in GENERIC_WORDS
            }
            for alias in words | {name.lower(), location_id.lower()}:
                owners.setdefault(alias, set()).add(location_id)
        # A word shared by two places identifies neither.
        aliases = {alias: next(iter(ids)) for alias, ids in owners.items() if len(ids) == 1}
        for alias, location_id in EXTRA_ALIASES.items():
            if location_id in self.location_names:
                aliases.setdefault(alias, location_id)
        return aliases

    def find_locations(self, text: str) -> list[tuple[int, str]]:
        """Returns (position, location id) for each distinct place mentioned, in reading order."""
        lowered = text.lower()
        spans = [
            (match.start(), match.end(), location_id)
            for alias, location_id in self._aliases.items()
            for match in re.finditer(rf"(?<!\w){re.escape(alias)}(?!\w)", lowered)
        ]
        spans.sort(key=lambda span: (span[0], -span[1]))
        found: list[tuple[int, str]] = []
        last_end = -1
        for start, end, location_id in spans:
            if start < last_end:
                continue
            last_end = end
            if location_id not in {known for _, known in found}:
                found.append((start, location_id))
        return found

    def resolve_location(self, text: str) -> Match:
        found = [location_id for _, location_id in self.find_locations(text)] or self._fuzzy_locations(text)
        if len(found) == 1:
            return Match(found[0], self.location_names[found[0]])
        names = [self.location_names[key] for key in found] or list(self.location_names.values())
        return Match(None, candidates=names[:MAX_CANDIDATES])

    def _fuzzy_locations(self, text: str) -> list[str]:
        aliases = [alias for alias in self._aliases if " " not in alias]
        matches: list[str] = []
        for word in re.findall(r"\w{5,}", text.lower()):
            close = difflib.get_close_matches(word, aliases, n=1, cutoff=FUZZY_CUTOFF)
            if close and self._aliases[close[0]] not in matches:
                matches.append(self._aliases[close[0]])
        return matches

    def resolve_road(self, text: str) -> Match:
        """Finds a road by id, by full name, or by the two places it joins."""
        lowered = text.lower()
        for road_id in re.findall(r"\broad_\w+", lowered):
            if road_id in self.roads:
                return Match(road_id, self.roads[road_id].name)

        named = [road for road in self.roads.values() if road.name.lower() in lowered]
        if len(named) == 1:
            return Match(named[0].id, named[0].name)

        mentioned = {location_id for _, location_id in self.find_locations(text)}
        joined = [road for road in self.roads.values() if road.ends <= mentioned]
        if len(joined) == 1:
            return Match(joined[0].id, joined[0].name)

        touching = [road for road in self.roads.values() if road.ends & mentioned]
        options = joined or touching or list(self.roads.values())
        return Match(None, candidates=[road.name for road in options][:MAX_CANDIDATES])

    def find_route_endpoints(self, text: str) -> tuple[str, str] | None:
        """Returns (origin id, destination id) when the text names two places."""
        found = self.find_locations(text)
        if len(found) < 2:
            return None
        first, second = found[0][1], found[1][1]
        origin_marker = re.search(r"\bfrom\b", text.lower())
        if origin_marker and found[0][0] < origin_marker.start() < found[1][0]:
            return second, first
        return first, second
