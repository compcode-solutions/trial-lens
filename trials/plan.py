"""Question -> structured filters. Plain rules, so the same question always searches the same records."""
from __future__ import annotations

import re
from dataclasses import dataclass

_STATUS = [  # longest phrase first: "not yet recruiting" must not read as "recruiting"
    (r"not\s+yet\s+recruiting|not\s+yet\s+open", "NOT_YET_RECRUITING"),
    (r"active,?\s+(?:but\s+)?not\s+recruiting|(?:no\s+longer|not|stopped|closed\s+to)\s+(?:currently\s+)?recruit(?:ing|ment)", "ACTIVE_NOT_RECRUITING"),
    (r"enrolling\s+by\s+invitation", "ENROLLING_BY_INVITATION"),
    (r"recruiting|recruits?\s+(?:in|from|at|people|patients|participants|adults|children)|enrolling|open\s+to\s+(?:new\s+)?(?:patients|participants)", "RECRUITING"),
    (r"completed|finished", "COMPLETED"),
    (r"terminated", "TERMINATED"),
    (r"withdrawn", "WITHDRAWN"),
    (r"suspended", "SUSPENDED"),
]
_ALIASES = {
    "usa": "United States", "u.s.a.": "United States", "u.s.": "United States", "united states of america": "United States",
    "america": "United States", "uk": "United Kingdom", "u.k.": "United Kingdom", "britain": "United Kingdom",
    "great britain": "United Kingdom", "england": "United Kingdom", "korea": "South Korea", "uae": "United Arab Emirates",
    "czech republic": "Czechia", "turkey": "Turkey (Türkiye)", "türkiye": "Turkey (Türkiye)",
}
_ROMAN = {"1": "1", "i": "1", "2": "2", "ii": "2", "3": "3", "iii": "3", "4": "4", "iv": "4"}
_PHASE = re.compile(r"\bphases?\s*((?:[1-4]|iv|i{1,3})(?:\s*(?:/|,|-|and|or|&)\s*(?:phase\s*)?(?:[1-4]|iv|i{1,3}))*)\b", re.I)
_NCT = re.compile(r"\bNCT\d{8}\b", re.I)


@dataclass(frozen=True)
class Filters:
    phases: tuple[str, ...] = ()  # any of
    status: str | None = None
    country: str | None = None
    nct_ids: tuple[str, ...] = ()

    @property
    def any(self) -> bool:
        return bool(self.phases or self.status or self.country or self.nct_ids)


def plan(question: str, known_countries: list[str]) -> Filters:
    """`known_countries`: the country names the stored records use; only those can become a filter."""
    if named := tuple(dict.fromkeys(x.upper() for x in _NCT.findall(question))):
        # "Is NCT… recruiting in India yet?" asks about that record. Filtering on the rest would hide it when the answer is no.
        return Filters(nct_ids=named)
    phases: list[str] = []
    for m in _PHASE.finditer(question):
        found = [_ROMAN[x.lower()] for x in re.findall(r"[1-4]|iv|i{1,3}", re.sub(r"phase|and|or", " ", m.group(1), flags=re.I), re.I)]
        if "-" in m.group(1) and len(found) == 2 and found[0] < found[1]:
            found = [str(n) for n in range(int(found[0]), int(found[1]) + 1)]
        early = re.search(r"\bearly\s+$", question[: m.start()], re.I) and found[0] == "1"
        phases += [f"PHASE{n}" for n in found[1 if early else 0 :]] + (["EARLY_PHASE1"] if early else [])
    status = next((value for pattern, value in _STATUS if re.search(rf"\b(?:{pattern})\b", question, re.I)), None)
    names = {c.lower(): c for c in known_countries} | {a: c for a, c in _ALIASES.items() if c in known_countries}
    country = None
    for name in sorted(names, key=len, reverse=True):
        if re.search(rf"(?<!\w)(?<!new ){re.escape(name)}(?!\w)", question, re.I):
            country = names[name]
            break
    if country is None and "United States" in known_countries and re.search(r"\b(?:in|across|within)\s+(?:the\s+)?US\b", question):
        country = "United States"  # capitals only: "tell us" is not a place
    return Filters(
        phases=tuple(dict.fromkeys(phases)),
        status=status,
        country=country,
    )


_T2D = re.compile(r"\bT2DM?\b|\btype\s+II\s+diabetes\b", re.I)
# "Without type 2 diabetes", "who do not have type 2 diabetes": up to five words, stopping at punctuation or and/or.
# "With or without" keeps its words, because those trials do take people who have it.
_LACKS = re.compile(r"(?<!\bor )(?<!\band )\b(?:without|do(?:es)?\s+not\s+have|not\s+diagnosed\s+with)(?:\s+(?!(?:and|or|but)\b)[\w'’/-]+){1,5}", re.I)


def one_wording(text: str) -> str:
    """Records and questions write the same illness in different ways; both sides go through here."""
    return _T2D.sub("type 2 diabetes", text)


def affirmed(text: str) -> str:
    """A record's text without what its people must NOT have: a trial in adults without diabetes is no diabetes trial."""
    return _LACKS.sub(" ", one_wording(text))


def topic(question: str, known_countries: list[str]) -> str:
    """The question without the words the filters already used, so "recruiting" or "India" is not searched for again."""
    out = _PHASE.sub(" ", one_wording(question))
    for pattern, _ in _STATUS:
        out = re.sub(rf"\b(?:{pattern})\b", " ", out, flags=re.I)
    for name in sorted({c.lower() for c in known_countries} | set(_ALIASES), key=len, reverse=True):
        out = re.sub(rf"(?<!\w)(?<!new ){re.escape(name)}(?!\w)", " ", out, flags=re.I)
    return re.sub(r"\bUS\b", " ", out)
