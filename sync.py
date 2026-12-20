"""Build a public snapshot only after every configured source has been read."""
import html
import json
import os
import re
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
API = "https://pages.map.naver.com/save-pages/api/maps-bookmark/v3/shares"


HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
           "Referer": "https://map.naver.com/", "Accept": "application/json, text/plain, */*", "Accept-Language": "ko-KR,ko;q=0.9"}
PAGE = 100  # Large single requests (limit=700+) intermittently return HTTP 500; pages of 100 via `start` are reliable.


def get_page(source, start, position):
    for attempt in range(8):
        try:
            with urlopen(Request(f"{API}/{source}/bookmarks?limit={PAGE}&start={start}", headers=HEADERS), timeout=30) as response:
                return json.load(response)
        except HTTPError as error:
            reason = f"HTTP {error.code}"
        except (OSError, ValueError) as error:
            reason = type(error).__name__
        print(f"Folder {position}, start {start}, attempt {attempt + 1}: {reason}", flush=True)
        time.sleep(min(60, 3 * 2 ** attempt))
    raise SystemExit("Source unavailable or incomplete; retaining published snapshot.")


def fetch(source, position):
    first = get_page(source, 0, position)
    expected = first["folder"]["bookmarkCount"]
    rows = list(first["bookmarkList"])
    start = len(rows)
    while len(rows) < expected:
        page = get_page(source, start, position)["bookmarkList"]
        if not page:
            break
        rows.extend(page)
        start += len(page)
    unique = {}
    for row in rows:  # paging can overlap if the folder changes mid-read
        unique[(row.get("sid"), row.get("bookmarkId"))] = row
    rows = list(unique.values())
    if len(rows) != expected:
        raise SystemExit(f"Folder {position}: received {len(rows)} of {expected}; retaining published snapshot.")
    first["bookmarkList"] = rows
    return first


def load_details():
    path = ROOT / "data" / "details.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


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


def write_outputs(ordered):
    output = ROOT / "data"
    output.mkdir(exist_ok=True)
    (output / "places.json").write_text(json.dumps(ordered, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# 저장 장소", "", f"중복 제거 후 {len(ordered)}곳", ""]
    for p in ordered:
        labels = (p["name"], p.get("address") or p["region"], " · ".join(x for x in (p["category"], p.get("subcategory")) if x), ", ".join(s["folder"] for s in p["sources"]))
        values = [html.escape(" ".join(label.split())).replace("[", "&#91;").replace("]", "&#93;") for label in labels]
        lines.append(f"- [{values[0]}]({p['url']}) · {values[1]} · {values[2]} · {values[3]}")
        if info := p.get("operating_info"):
            for key, label in (("hours", "운영시간"), ("closed", "휴무"), ("last_entry", "입장 마감"), ("last_order", "주문 마감")):
                if key in info:
                    lines.append(f"  - {label} · {info[key]}")
            lines.append(f"  - [출처]({info['source']}) · 확인일 {info['checked_on']}")
    (output / "places.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    sources = os.environ["PLACE_SOURCE_IDS"].split()
    if len(set(sources)) != 3 or not all(re.fullmatch("[0-9a-f]{32}", s) for s in sources):
        raise SystemExit("Expected three distinct shared-folder identifiers.")
    places = {}
    folders = []
    operating_info = json.loads((ROOT / "operating-info.json").read_text(encoding="utf-8"))
    for position, source in enumerate(sources, 1):
        data = fetch(source, position)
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
    details = load_details()
    for sid, place in places.items():
        if sub := details.get(sid, {}).get("subcategory"):
            place["subcategory"] = sub
    ordered = sorted(places.values(), key=lambda p: (p["region"], p["name"], p["url"]))
    if private_path := os.environ.get("PLACE_PRIVATE_SNAPSHOT"):
        target = Path(private_path).resolve()
        if target.is_relative_to(ROOT):
            raise SystemExit("Keep the private snapshot outside the public repository.")
        temporary = target.with_suffix(".tmp")
        temporary.write_text(json.dumps(folders, ensure_ascii=False), encoding="utf-8")
        temporary.replace(target)
    write_outputs(ordered)
    print(f"Verified all three sources; {len(ordered)} distinct places.")


if __name__ == "__main__":
    main()
