"""Search the published snapshot of saved Naver places.

Every term must match (AND). A term matches when it, or one of its synonyms,
appears in the name, address, region, category, sub-category, place ID or
folder name. One-letter terms only match whole category words, so "술"
does not hit "미술관". A station or neighbourhood name ("강남역", "을지로",
"삼성화재") becomes the search centre: places saved under that name or within
--radius metres match, and results are sorted by distance.
"""
import argparse
import collections
import datetime as dt
import json
import math
import re
import sys
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

URL = "https://raw.githubusercontent.com/june-oh/preferred-places/refs/heads/main/data/places.json"

# Everyday words -> words that actually appear in Naver categories / sub-categories.
DRINK = ["BAR", "주점", "술집", "이자카야", "포차", "와인", "맥주", "호프", "펍", "칵테일", "오뎅,꼬치", "바(BAR)"]
MEAT = ["고기", "육류", "돼지고기", "소고기", "갈비", "삼겹살", "곱창", "양고기", "닭갈비", "구이", "숯불", "한우", "막창"]
SYNONYMS = {
    "맛집": ["음식점"], "밥집": ["음식점"], "식당": ["음식점"], "밥": ["음식점"], "점심": ["음식점"], "저녁": ["음식점"],
    "술집": DRINK, "술": DRINK, "바": ["BAR", "바(BAR)", "와인", "칵테일"], "와인바": ["와인", "바(BAR)"],
    "회식": ["음식점", "주점", "BAR"] + MEAT,
    "숙소": ["숙박", "호텔", "펜션", "모텔", "리조트", "게스트하우스", "한옥스테이", "스테이", "민박", "전통숙소"],
    "호텔": ["호텔", "숙박"], "펜션": ["펜션", "숙박"],
    "커피": ["카페"], "디저트": ["디저트", "베이커리", "케이크", "빵", "빙수"], "빵": ["베이커리", "빵", "디저트"],
    "고기": MEAT, "고깃집": MEAT, "삼겹살": ["삼겹살", "돼지고기"], "소고기": ["소고기", "한우"],
    "회": ["횟집", "생선회", "해산물"], "횟집": ["횟집", "생선회", "해산물"],
    "초밥": ["초밥", "스시", "롤"], "스시": ["초밥", "스시", "롤"], "일식": ["일식", "일본", "초밥", "라면", "우동", "돈가스"],
    "파스타": ["파스타", "스파게티", "이탈리아"], "피자": ["피자"], "양식": ["양식", "이탈리아", "프랑스", "스테이크"],
    "국밥": ["국밥", "곰탕", "설렁탕", "해장국", "순대"], "면": ["국수", "냉면", "칼국수", "라면", "우동", "쌀국수", "소바"],
    "중식": ["중식", "중국"], "한식": ["한식", "한정식"], "브런치": ["브런치"],
    "데이트": ["음식점", "카페", "BAR", "여가", "생활/문화", "여행"],
    "놀거리": ["여가", "생활/문화", "여행", "공연", "전시", "체험", "테마파크"],
}
BROADENED = {"파스타": "파스타·스파게티가 이름·세부업종에 없으면 이탈리아음식까지만 넓힌다. 그냥 '양식'은 파스타집이 아닐 수 있다."}

# Centres (lat, lon) for station / neighbourhood terms and --near.
PLACES = {
    "삼성화재": (37.495999, 127.026361), "서초사옥": (37.495999, 127.026361),
    "강남역": (37.497952, 127.027619), "역삼역": (37.500622, 127.036456), "신논현역": (37.504598, 127.025060),
    "양재역": (37.484147, 127.034631), "교대역": (37.493415, 127.014279), "서초역": (37.491897, 127.007917),
    "선릉역": (37.504503, 127.049008), "삼성역": (37.508844, 127.063160), "논현역": (37.511093, 127.021415),
    "신사역": (37.516334, 127.020114), "압구정역": (37.527072, 127.028461), "고속터미널역": (37.504810, 127.004943),
    "가로수길": (37.521000, 127.023000), "압구정로데오": (37.527400, 127.040000),
    "잠실역": (37.513305, 127.100129), "송리단길": (37.510000, 127.104000), "성수역": (37.544581, 127.055961),
    "서울숲": (37.544400, 127.037400), "건대입구역": (37.540693, 127.070230),
    "홍대입구역": (37.557527, 126.924467), "합정역": (37.549463, 126.913739), "연남동": (37.562700, 126.925600),
    "망원동": (37.556000, 126.910100), "상수역": (37.547716, 126.922852), "신촌역": (37.555134, 126.936893),
    "을지로": (37.566306, 126.991696), "을지로3가역": (37.566306, 126.991696), "을지로입구역": (37.566014, 126.982618),
    "명동": (37.560900, 126.986200), "시청역": (37.565715, 126.977088), "광화문역": (37.571607, 126.976550),
    "종각역": (37.570161, 126.982923), "익선동": (37.574300, 126.989800), "서촌": (37.579300, 126.970700),
    "북촌": (37.582600, 126.983700), "삼청동": (37.585000, 126.981700), "성수동": (37.544581, 127.055961),
    "이태원역": (37.534500, 126.994600), "한남동": (37.534700, 127.000600), "용산역": (37.529849, 126.964561),
    "서울역": (37.554648, 126.972559), "여의도역": (37.521624, 126.924191), "문래동": (37.518000, 126.895000),
    "판교역": (37.394761, 127.111217),
}
ALIASES = {"홍대": "홍대입구역", "건대": "건대입구역", "성수": "성수역", "합정": "합정역", "연남": "연남동", "망원": "망원동",
           "이태원": "이태원역", "한남": "한남동", "신촌": "신촌역", "명동역": "명동", "문래": "문래동", "회사": "삼성화재"}


def normalize(text):
    return "".join(str(text).casefold().split())


def known_place(term):
    key = term.strip()
    key = ALIASES.get(key, key)
    for cand in (key, key + "역"):
        if cand in PLACES:
            return cand
    return None


def distance_m(a, b):
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def walk_min(metres):
    return max(1, math.ceil(metres * 1.3 / 70))  # street detour ~1.3x, 70 m/min, rounded up


def parse_near(value):
    if m := re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*", value):
        return value, (float(m[1]), float(m[2]))
    name = known_place(value)
    if not name:
        close = [p for p in PLACES if value[:2] in p] or list(PLACES)[:12]
        sys.exit(f"Unknown place for --near: {value}. Try: {', '.join(close)} — or give 'lat,lon'.")
    return name, PLACES[name]


def term_match(term, place):
    """Return 'word→field' explaining the match, or None."""
    fields = {"이름": place.get("name", ""), "주소": place.get("address", ""), "지역": place.get("region", ""),
              "업종": place.get("category", ""), "세부업종": place.get("subcategory", ""), "ID": place.get("sid", ""),
              "폴더": " ".join(s["folder"] for s in place.get("sources", []))}
    words = [term] + SYNONYMS.get(term.strip(), [])
    for w in words:
        nw = normalize(w)
        if len(nw) <= 1:  # one-letter words: whole category tokens only
            tokens = {normalize(t) for k in ("업종", "세부업종") for t in re.split(r"[,/·\s]", fields[k]) if t}
            if nw in tokens:
                return f"{w}→업종"
            continue
        for label, value in fields.items():
            if nw in normalize(value):
                return (f"{w}→{label}" if w == term else f"{term}≈{w}→{label}")
    return None


def latest_saved(places):
    stamps = [s.get("lastUpdateTime", 0) for p in places for s in p.get("sources", [])]
    return dt.datetime.fromtimestamp(max(stamps) / 1000).strftime("%Y-%m-%d %H:%M") if stamps else "unknown"


def brief(place):
    keys = ("name", "category", "subcategory", "address", "url", "folders", "dist_m", "walk_min", "matched", "operating_info")
    out = dict(place, folders=", ".join(s["folder"] for s in place.get("sources", [])))
    return {k: out[k] for k in keys if out.get(k) not in (None, "", [])}


def hints(places, terms, center, radius):
    """Explain an empty result instead of silently returning nothing."""
    out = []
    for term in terms:
        if known_place(term):
            continue
        alone = [p for p in places if term_match(term, p)]
        if not alone:
            out.append(f"'{term}'은(는) 저장 장소 전체에 없다. 다른 말이나 넓은 업종(음식점·카페)으로 찾아라.")
            continue
        regions = collections.Counter(p.get("region", "?") for p in alone).most_common(5)
        msg = f"'{term}'은(는) 전체 {len(alone)}곳에 있다: " + ", ".join(f"{r} {n}" for r, n in regions)
        if center:
            near = min(alone, key=lambda p: distance_m((p["py"], p["px"]), center[1]))
            d = distance_m((near["py"], near["px"]), center[1])
            msg += f". {center[0]}에서 가장 가까운 곳은 {near['name']} ({round(d)}m, 반경 {radius}m 밖)"
        out.append(msg)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("terms", nargs="*")
    parser.add_argument("--near", help="Centre: station/neighbourhood (강남역, 을지로, 삼성화재 ...) or 'lat,lon'")
    parser.add_argument("--radius", type=int, default=1000, help="Metres around the centre (default 1000)")
    parser.add_argument("--walk", type=int, help="Walking minutes around the centre; sets --radius to minutes×70÷1.3")
    parser.add_argument("--place-url", help="Find a saved place by its Naver Map / mobile Place link (looked up in the snapshot)")
    parser.add_argument("--file", type=Path, help="Search a local snapshot instead of the published one")
    parser.add_argument("--limit", type=int, default=10, help="Places to print (default 10)")
    parser.add_argument("--full", action="store_true", help="Print every stored field instead of the short form")
    args = parser.parse_args()
    if args.walk:
        args.radius = round(args.walk * 70 / 1.3)
    if args.limit < 1 or args.radius < 1:
        parser.error("--limit and --radius must be positive")
    target_url = None
    if args.place_url:
        match = re.fullmatch(r"https://(?:map\.naver\.com/p/(?:entry/place|search/[^/?#]+/place)|m\.place\.naver\.com/[a-z]+)/([0-9]+)(?:/[^?#]*)?(?:[?#].*)?", args.place_url)
        if not match:
            parser.error("--place-url expects an expanded Naver place detail link")
        target_url = "https://map.naver.com/p/entry/place/" + match[1]

    terms = list(args.terms)
    center = parse_near(args.near) if args.near else None
    station_terms = [t for t in terms if known_place(t)]
    if not center and station_terms:  # first station term becomes the centre
        name = known_place(station_terms[0])
        center = (name, PLACES[name])
    if args.walk and not center:
        parser.error("--walk needs a centre: --near 강남역 or a station term")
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
        pos = (place["py"], place["px"]) if "py" in place and "px" in place else None
        d = distance_m(pos, center[1]) if center and pos else None
        why, ok = [], True
        for term in terms:
            if (st := known_place(term)):
                hit = term_match(term, place)
                if not hit and pos and distance_m(pos, PLACES[st]) <= args.radius:
                    hit = f"{st} 반경 {args.radius}m"
            else:
                hit = term_match(term, place)
            if not hit:
                ok = False
                break
            why.append(hit)
        if not ok:
            continue
        if args.near and (d is None or d > args.radius):
            continue
        place = dict(place, matched=why)
        if d is not None:
            place["dist_m"], place["walk_min"] = round(d), walk_min(d)
        matches.append(place)
    if center:
        matches.sort(key=lambda p: p.get("dist_m", 10 ** 9))
    sys.stdout.reconfigure(encoding="utf-8")
    result = {"total": len(matches), "snapshot_latest_saved": latest_saved(places)}
    if center:
        result["center"] = f"{center[0]} (반경 {args.radius}m, 도보 약 {walk_min(args.radius)}분)"
    notes = [BROADENED[t] for t in terms if t in BROADENED]
    if not matches and not target_url:
        notes += hints(places, terms, center, args.radius)
    if notes:
        result["notes"] = notes
    result["places"] = matches[:args.limit] if args.full else [brief(p) for p in matches[:args.limit]]
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
