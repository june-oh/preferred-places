"""Search the published snapshot, requiring each term to match a public field."""
import argparse
import json
import re
import sys
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

URL = "https://raw.githubusercontent.com/june-oh/preferred-places/refs/heads/main/data/places.json"


def normalize(text):
    return "".join(text.casefold().split())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("terms", nargs="*")
    parser.add_argument("--place-url", help="Look up a saved Naver Map or mobile Place detail URL")
    parser.add_argument("--file", type=Path, help="Search an explicit local snapshot")
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")
    target_url = None
    if args.place_url:
        match = re.fullmatch(r"https://(?:map\.naver\.com/p/(?:entry/place|search/[^/?#]+/place)|m\.place\.naver\.com/[a-z]+)/([0-9]+)(?:/[^?#]*)?(?:[?#].*)?", args.place_url)
        if not match:
            parser.error("--place-url expects an expanded Naver place detail link")
        target_url = "https://map.naver.com/p/entry/place/" + match[1]
    try:
        if args.file:
            places = json.loads(args.file.read_text(encoding="utf-8"))
        else:
            with urlopen(URL, timeout=20) as response:
                places = json.load(response)
    except (OSError, URLError, ValueError) as error:
        sys.exit(f"Snapshot unavailable: {error}")
    matches = []
    for place in places:
        if target_url and place["url"] != target_url:
            continue
        fields = [normalize(place.get(key, "")) for key in ("name", "region", "category", "address", "sid")]
        fields.extend(normalize(source["folder"]) for source in place.get("sources", []))
        if all(any(normalize(term) in field for field in fields) for term in args.terms):
            matches.append(place)
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps({"total": len(matches), "places": matches[:args.limit]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
