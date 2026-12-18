"""ClinicalTrials.gov API v2 study -> one flat row, and the text chunks that are searched."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

NCT = re.compile(r"^NCT\d{8}$")


@dataclass(frozen=True)
class Trial:
    nct_id: str
    title: str
    status: str  # overall status, e.g. RECRUITING
    phases: tuple[str, ...]  # PHASE3, or PHASE2 + PHASE3, or NA; empty when the record gives none
    conditions: tuple[str, ...]
    interventions: tuple[str, ...]
    # Country -> the statuses of its sites. A trial can be RECRUITING overall while its sites in one
    # country have not opened; a site without a status (closed trials) adds nothing to the set.
    countries: dict[str, tuple[str, ...]]
    summary: str
    eligibility: str
    outcomes: tuple[str, ...]
    sex: str
    minimum_age: str
    maximum_age: str
    start_date: str
    completion_date: str
    last_update: str

    @property
    def url(self) -> str:
        return f"https://clinicaltrials.gov/study/{self.nct_id}"


@dataclass(frozen=True)
class Chunk:
    nct_id: str
    kind: str  # summary | eligibility | outcomes
    ordinal: int
    text: str
    meta: dict = field(default_factory=dict, compare=False)


def _clean(text: object) -> str:
    # NUL is not valid in Postgres text; the rest is layout only.
    s = str(text or "").replace("\x00", "")
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t\r\f\v]+", " ", s)).strip()


def _unique(values) -> tuple[str, ...]:
    return tuple(dict.fromkeys(v for v in (_clean(x) for x in values) if v))


def normalise(study: dict) -> Trial:
    p = study.get("protocolSection") or {}
    ident = p.get("identificationModule") or {}
    nct = _clean(ident.get("nctId"))
    if not NCT.match(nct):
        raise ValueError(f"not an NCT id: {nct!r}")
    st = p.get("statusModule") or {}
    design = p.get("designModule") or {}
    elig = p.get("eligibilityModule") or {}
    countries: dict[str, list[str]] = {}
    for loc in (p.get("contactsLocationsModule") or {}).get("locations") or []:
        country = _clean(loc.get("country"))
        if not country:
            continue
        seen = countries.setdefault(country, [])
        site = _clean(loc.get("status"))
        if site and site not in seen:
            seen.append(site)
    return Trial(
        nct_id=nct,
        title=_clean(ident.get("briefTitle") or ident.get("officialTitle")),
        status=_clean(st.get("overallStatus")) or "UNKNOWN",
        phases=_unique(design.get("phases") or []),
        conditions=_unique((p.get("conditionsModule") or {}).get("conditions") or []),
        interventions=_unique(i.get("name") for i in (p.get("armsInterventionsModule") or {}).get("interventions") or []),
        countries={c: tuple(sorted(s)) for c, s in sorted(countries.items())},
        summary=_clean((p.get("descriptionModule") or {}).get("briefSummary")),
        eligibility=_clean(elig.get("eligibilityCriteria")),
        outcomes=_unique(o.get("measure") for o in (p.get("outcomesModule") or {}).get("primaryOutcomes") or []),
        sex=_clean(elig.get("sex")),
        minimum_age=_clean(elig.get("minimumAge")),
        maximum_age=_clean(elig.get("maximumAge")),
        start_date=_clean((st.get("startDateStruct") or {}).get("date")),
        completion_date=_clean((st.get("completionDateStruct") or {}).get("date")),
        last_update=_clean((st.get("lastUpdatePostDateStruct") or {}).get("date")),
    )


def split_text(text: str, limit: int = 1200) -> list[str]:
    """Pieces of at most `limit` characters, cut at a line end, then a sentence end, then a space."""
    out: list[str] = []
    rest = text.strip()
    while len(rest) > limit:
        window = rest[: limit + 1]
        cut = next((i + len(sep) for sep in ("\n", ". ", " ") if (i := window.rfind(sep)) >= limit // 2), limit)
        out.append(rest[:cut].strip())
        rest = rest[cut:].strip()
    return [*out, rest] if rest else out


def chunks(t: Trial) -> list[Chunk]:
    """Every chunk starts with the title and conditions, so a piece of eligibility text still says which disease it is about."""
    head = f"{t.title}\nConditions: {', '.join(t.conditions)}\nInterventions: {', '.join(t.interventions)}"
    out = [Chunk(t.nct_id, "summary", i, f"{head}\n{piece}") for i, piece in enumerate(split_text(t.summary) or [""])]
    for kind, body in (("eligibility", t.eligibility), ("outcomes", "\n".join(t.outcomes))):
        out += [Chunk(t.nct_id, kind, i, f"{head}\n{piece}") for i, piece in enumerate(split_text(body))]
    return out
