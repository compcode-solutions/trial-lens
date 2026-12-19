"""Fetch ClinicalTrials.gov API v2 pages for spec 225 R1 (C-288).

python scripts/fetch_raw_pages.py           the first 700 records per condition (replaces every page)
python scripts/fetch_raw_pages.py --india   adds the recruiting phase 2 and 3 trials with a site in India that the pages miss
"""
from __future__ import annotations

import csv
import json
import re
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


# Records name people: site contacts, officials, investigators, the contact for results. The app needs none of it,
# and this repository is public, so it is removed wherever it appears, not module by module.
PERSONAL = {"centralContacts", "overallOfficials", "contacts", "pointOfContact", "investigatorFullName", "investigatorTitle",
            "oldNameTitle", "email", "phone", "phoneExt",
            "zip"}  # not personal, but hospitals type phone numbers into it, and the app does not read it
EMAIL = re.compile(r"[\w.+%-]+@[\w-]+(?:\.[\w-]+)+")


def redact(node):
    if isinstance(node, dict):
        return {k: redact(v) for k, v in node.items() if k not in PERSONAL}
    if isinstance(node, list):
        return [redact(v) for v in node]
    return EMAIL.sub("[email removed]", node) if isinstance(node, str) else node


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
        payload = redact({"studies": studies})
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


def add_india(root: Path) -> int:
    """The pages are the registry's first 700 hits per condition, so they miss trials the demo is asked about.
    This adds one file per condition, `india-recruiting.json`, and leaves the pages as they are."""
    manifest = root / "MANIFEST.csv"
    with manifest.open(newline="", encoding="utf-8") as fh:
        rows = [r for r in csv.reader(fh) if r and not r[1].endswith("/india-recruiting.json")]
    saved = {s["protocolSection"]["identificationModule"]["nctId"] for p in root.glob("*/page-*.json")
             for s in json.loads(p.read_text(encoding="utf-8"))["studies"]}
    for slug, query in CONDITIONS:
        params = {"query.cond": query, "filter.overallStatus": "RECRUITING", "query.locn": "AREA[LocationCountry]India",
                  "filter.advanced": "AREA[Phase](PHASE2 OR PHASE3)", "pageSize": "1000"}
        fetched_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with urllib.request.urlopen(f"{BASE}?{urllib.parse.urlencode(params)}", timeout=120) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        if raw.get("nextPageToken"):
            raise RuntimeError(f"{slug}: more than one page, so this list would be cut short")
        new = [s for s in raw["studies"] if s["protocolSection"]["identificationModule"]["nctId"] not in saved]
        saved |= {s["protocolSection"]["identificationModule"]["nctId"] for s in new}
        name = f"{slug}/india-recruiting.json"
        (root / name).write_text(json.dumps(redact({"studies": new}), ensure_ascii=False), encoding="utf-8")
        rows.append([slug, name, str(len(new)), fetched_at])
        print(f"{name}: {len(raw['studies'])} found, {len(new)} new")
    with manifest.open("w", newline="", encoding="utf-8") as fh:
        csv.writer(fh, lineterminator="\n").writerows(rows)
    return 0


def main() -> int:
    root = Path(__file__).resolve().parents[1] / "data" / "raw"
    if "--india" in sys.argv[1:]:
        return add_india(root)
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
