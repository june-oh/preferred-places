"""Build a public snapshot only after every configured source has been read."""
import html
import json
import os
import re
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
API = "https://pages.map.naver.com/save-pages/api/maps-bookmark/v3/shares"


def fetch(source, position):
    limits = [5000, 100, 1000, 4999, 4998]
    for attempt, limit in enumerate(limits):
        try:
            with urlopen(f"{API}/{source}/bookmarks?limit={limit}", timeout=30) as response:
                data = json.load(response)
            rows = data["bookmarkList"]
            expected = data["folder"]["bookmarkCount"]
            if len(rows) == expected:
                return rows
            reason = f"received {len(rows)} of {expected} bookmarks"
            if expected > limit and attempt + 1 < len(limits):
                limits[attempt + 1] = max(expected, limits[attempt + 1])
        except HTTPError as error:
            reason = f"HTTP {error.code}"
        except (OSError, ValueError, KeyError) as error:
            reason = type(error).__name__
        print(f"Folder {position}, attempt {attempt + 1}, limit {limit}: {reason}", flush=True)
        if attempt + 1 < len(limits):
            time.sleep(2 ** attempt)
    raise SystemExit("Source unavailable or incomplete; retaining published snapshot.")


def region(address):
    # Naver bookmark addresses normally start with province, city/district and dong.
    parts = []
    for word in (address or "").split():
        if any(c.isdigit() for c in word) and not word.endswith(("동", "가", "리")):
            break
        if parts and not word.endswith(("시", "군", "구", "읍", "면", "동", "가", "리")):
            break
        parts.append(word)
    return " ".join(parts)


def main():
    sources = os.environ["PLACE_SOURCE_IDS"].split()
    if len(set(sources)) != 3 or not all(re.fullmatch("[0-9a-f]{32}", s) for s in sources):
        raise SystemExit("Expected three distinct shared-folder identifiers.")
    places = {}
    operating_info = json.loads((ROOT / "operating-info.json").read_text(encoding="utf-8"))
    for position, source in enumerate(sources, 1):
        for row in fetch(source, position):
            sid = str(row.get("sid", ""))
            if not (row.get("type") == "place" and sid.isascii() and sid.isdigit() and row.get("name")):
                raise SystemExit("Unsupported bookmark; retaining published snapshot.")
            places[sid] = dict(name=row["name"], region=region(row.get("address")),
                               category=row.get("mcidName") or "", url=f"https://map.naver.com/p/entry/place/{sid}")
            if sid in operating_info:
                places[sid]["operating_info"] = operating_info[sid]
    ordered = sorted(places.values(), key=lambda p: (p["region"], p["name"], p["url"]))
    output = ROOT / "data"
    output.mkdir(exist_ok=True)
    (output / "places.json").write_text(json.dumps(ordered, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# 저장 장소", "", f"중복 제거 후 {len(ordered)}곳", ""]
    for p in ordered:
        values = [html.escape(" ".join(p[k].split())).replace("[", "&#91;").replace("]", "&#93;") for k in ("name", "region", "category")]
        lines.append(f"- [{values[0]}]({p['url']}) · {values[1]} · {values[2]}")
        if info := p.get("operating_info"):
            for key, label in (("hours", "운영시간"), ("closed", "휴무"), ("last_entry", "입장 마감"), ("last_order", "주문 마감")):
                if key in info:
                    lines.append(f"  - {label} · {info[key]}")
            lines.append(f"  - [출처]({info['source']}) · 확인일 {info['checked_on']}")
    (output / "places.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Verified all three sources; {len(ordered)} distinct places.")


if __name__ == "__main__":
    main()
