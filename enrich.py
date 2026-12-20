"""Add Naver sub-categories (e.g. 이자카야, 돼지고기구이) to saved places.

Reads data/places.json, looks up places missing from data/details.json through
Naver Map's public place summary, stores the result in data/details.json and
rewrites data/places.json and data/places.md with a `subcategory` field.
Lookups that fail are skipped and retried on the next run.
"""
import json
import sys
import time
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen

import sync

ROOT = Path(__file__).resolve().parent
DETAILS = ROOT / "data" / "details.json"
SUMMARY = "https://map.naver.com/p/api/place/summary/{}"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
           "Referer": "https://map.naver.com/"}
MAX_PER_RUN = int(sys.argv[1]) if len(sys.argv) > 1 else 400


def lookup(sid):
    with urlopen(Request(SUMMARY.format(sid), headers=HEADERS), timeout=10) as response:
        detail = json.load(response)["data"]["placeDetail"]
    category = detail.get("category")
    if isinstance(category, dict):
        category = category.get("category") or ""
    return {"subcategory": category or "", "checked_on": date.today().isoformat()}


def main():
    places = json.loads((ROOT / "data" / "places.json").read_text(encoding="utf-8"))
    details = sync.load_details()
    todo = [p["sid"] for p in places if p["sid"] not in details][:MAX_PER_RUN]
    failed = 0
    for i, sid in enumerate(todo, 1):
        try:
            details[sid] = lookup(sid)
        except Exception as error:  # network, format change, removed place
            failed += 1
            print(f"{sid}: {type(error).__name__}", flush=True)
            if failed >= 15 and len([1 for x in todo[max(0,i-15):i] if x not in details]) >= 15:
                print("Summary lookups are failing; stopping early.", flush=True)
                break
        time.sleep(1.2)
    DETAILS.write_text(json.dumps(dict(sorted(details.items())), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for place in places:
        if sub := details.get(place["sid"], {}).get("subcategory"):
            place["subcategory"] = sub
    sync.write_outputs(places)
    have = sum(1 for p in places if p.get("subcategory"))
    print(f"Looked up {len(todo) - failed} of {len(todo)} new places; {have} of {len(places)} have a sub-category.")


if __name__ == "__main__":
    main()
