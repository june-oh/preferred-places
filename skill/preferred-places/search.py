"""Search the published snapshot, requiring each term to match a public field."""
import argparse
import json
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
    parser.add_argument("--file", type=Path, help="Search an explicit local snapshot")
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")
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
        fields = [normalize(place[key]) for key in ("name", "region", "category")]
        if all(any(normalize(term) in field for field in fields) for term in args.terms):
            matches.append(place)
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps({"total": len(matches), "places": matches[:args.limit]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
