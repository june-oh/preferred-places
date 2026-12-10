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


def fetch(source, position, snapshot_size):
    limit = 100
    # Some folders return HTTP 500 instead of a partial first page.
    fallback_limits = [snapshot_size, 1000, 5000, 4999]
    minimum = 1
    for attempt in range(len(fallback_limits) + 1):
        try:
            with urlopen(f"{API}/{source}/bookmarks?limit={limit}", timeout=30) as response:
                data = json.load(response)
            rows = data["bookmarkList"]
            expected = data["folder"]["bookmarkCount"]
            if len(rows) == expected:
                return data
            reason = f"received {len(rows)} of {expected} bookmarks"
            minimum = expected
            if expected > limit:
                limit = expected
                continue
        except HTTPError as error:
            reason = f"HTTP {error.code}"
        except (OSError, ValueError, KeyError) as error:
            reason = type(error).__name__
        print(f"Folder {position}, attempt {attempt + 1}, limit {limit}: {reason}", flush=True)
        if attempt < len(fallback_limits):
            limit = max(minimum, fallback_limits[attempt])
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
    folders = []
    snapshot_path = ROOT / "data" / "places.json"
    snapshot_size = len(json.loads(snapshot_path.read_text(encoding="utf-8"))) if snapshot_path.exists() else 500
    operating_info = json.loads((ROOT / "operating-info.json").read_text(encoding="utf-8"))
    for position, source in enumerate(sources, 1):
        data = fetch(source, position, snapshot_size)
        folders.append(data)
        for row in data["bookmarkList"]:
            sid = str(row.get("sid", ""))
            if not (row.get("type") == "place" and sid.isascii() and sid.isdigit() and row.get("name")):
                raise SystemExit("Unsupported bookmark; retaining published snapshot.")
            place = places.setdefault(sid, dict(name=row["name"], region=region(row.get("address")),
                category=row.get("mcidName") or "", url=f"https://map.naver.com/p/entry/place/{sid}", sid=sid, sources=[]))
            for key in ("address", "px", "py", "type", "mcid", "rcode", "cidPath", "available", "isIndoor"):
                if row.get(key) is not None:
                    place[key] = row[key]
            membership = {"folder": data["folder"]["name"]}
            for key in ("creationTime", "lastUpdateTime", "useTime", "order"):
                if row.get(key) is not None:
                    membership[key] = row[key]
            place["sources"].append(membership)
            if sid in operating_info:
                places[sid]["operating_info"] = operating_info[sid]
    ordered = sorted(places.values(), key=lambda p: (p["region"], p["name"], p["url"]))
    if private_path := os.environ.get("PLACE_PRIVATE_SNAPSHOT"):
        target = Path(private_path).resolve()
        if target.is_relative_to(ROOT):
            raise SystemExit("Keep the private snapshot outside the public repository.")
        temporary = target.with_suffix(".tmp")
        temporary.write_text(json.dumps(folders, ensure_ascii=False), encoding="utf-8")
        temporary.replace(target)
    output = ROOT / "data"
    output.mkdir(exist_ok=True)
    (output / "places.json").write_text(json.dumps(ordered, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# 저장 장소", "", f"중복 제거 후 {len(ordered)}곳", ""]
    for p in ordered:
        labels = (p["name"], p.get("address") or p["region"], p["category"], ", ".join(s["folder"] for s in p["sources"]))
        values = [html.escape(" ".join(label.split())).replace("[", "&#91;").replace("]", "&#93;") for label in labels]
        lines.append(f"- [{values[0]}]({p['url']}) · {values[1]} · {values[2]} · {values[3]}")
        if info := p.get("operating_info"):
            for key, label in (("hours", "운영시간"), ("closed", "휴무"), ("last_entry", "입장 마감"), ("last_order", "주문 마감")):
                if key in info:
                    lines.append(f"  - {label} · {info[key]}")
            lines.append(f"  - [출처]({info['source']}) · 확인일 {info['checked_on']}")
    (output / "places.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Verified all three sources; {len(ordered)} distinct places.")


if __name__ == "__main__":
    main()
