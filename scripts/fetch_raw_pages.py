"""Fetch ClinicalTrials.gov API v2 pages for spec 225 R1 (C-288)."""
from __future__ import annotations

import csv
import json
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = "https://clinicaltrials.gov/api/v2/studies"
CONDITIONS = [
    ("type-2-diabetes", "type 2 diabetes"),
    ("breast-cancer", "breast cancer"),
    ("alzheimers", "Alzheimer's"),
]
MAX_PER_CONDITION = 700
PAGE_SIZE = 100


def redact_page(data: dict) -> dict:
    for study in data.get("studies") or []:
        clm = (study.get("protocolSection") or {}).get("contactsLocationsModule")
        if not clm:
            continue
        clm.pop("centralContacts", None)
        clm.pop("overallOfficials", None)
        for loc in clm.get("locations") or []:
            loc.pop("contacts", None)
    return data


def fetch_condition(slug: str, query: str, out_dir: Path, manifest_rows: list) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    token: str | None = None
    total = 0
    page = 0
    fetched_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    while total < MAX_PER_CONDITION:
        params: dict[str, str] = {"query.cond": query, "pageSize": str(PAGE_SIZE)}
        if token:
            params["pageToken"] = token
        url = f"{BASE}?{urllib.parse.urlencode(params)}"
        with urllib.request.urlopen(url, timeout=120) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        studies = raw.get("studies") or []
        if not studies:
            break
        page += 1
        fname = f"page-{page:04d}.json"
        payload = redact_page({"studies": studies})
        path = out_dir / fname
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        count = len(studies)
        total += count
        manifest_rows.append((slug, f"{slug}/{fname}", count, fetched_at))
        print(f"{slug} {fname}: {count} (total {total})")
        token = raw.get("nextPageToken")
        if not token:
            break
        if total >= MAX_PER_CONDITION:
            break
    return total


def main() -> int:
    root = Path(__file__).resolve().parents[1] / "data" / "raw"
    root.mkdir(parents=True, exist_ok=True)
    manifest_rows: list[tuple[str, str, int, str]] = []
    totals: dict[str, int] = {}

    for slug, query in CONDITIONS:
        totals[slug] = fetch_condition(slug, query, root / slug, manifest_rows)

    manifest_path = root / "MANIFEST.csv"
    with manifest_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["condition", "file", "count", "fetched_at"])
        for row in manifest_rows:
            w.writerow(row)

    print("totals:", totals, "sum", sum(totals.values()))
    return 0


if __name__ == "__main__":
    sys.exit(main())