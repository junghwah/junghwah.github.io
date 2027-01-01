#!/usr/bin/env python3
"""실손24 참여 요양기관 목록을 공공데이터포털 API에서 받아 지역별 JSON 조각으로 만듭니다.

환경 변수 DATA_GO_KR_SILSON24_KEY 로 인증키를 받습니다. 키는 파일·로그 어디에도 기록하지 않습니다.

사용 예:
    python3 scripts/update_silson24.py                # claim-helper/data/ 갱신 (저장소 루트 기준)
    python3 scripts/update_silson24.py --out DIR      # 다른 폴더로 출력
"""
import argparse
import datetime
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

API_URL = "https://apis.data.go.kr/B552772/silson24/recuperation-institutions"
PAGE_SIZE = 1000
SOURCE = "보험개발원 실손24 참여 요양기관 안내 서비스 (공공데이터포털)"

# 표준 순서: 서울·경기·인천·부산·대구·광주·대전·울산·세종·강원·충북·충남·전북·전남·경북·경남·제주
REGIONS = [
    ("seoul", "서울"),
    ("gyeonggi", "경기"),
    ("incheon", "인천"),
    ("busan", "부산"),
    ("daegu", "대구"),
    ("gwangju", "광주"),
    ("daejeon", "대전"),
    ("ulsan", "울산"),
    ("sejong", "세종"),
    ("gangwon", "강원"),
    ("chungbuk", "충북"),
    ("chungnam", "충남"),
    ("jeonbuk", "전북"),
    ("jeonnam", "전남"),
    ("gyeongbuk", "경북"),
    ("gyeongnam", "경남"),
    ("jeju", "제주"),
]

PROV = [
    ("seoul", ["서울특별시", "서울득별시", "서울시", "서울"]),
    ("gyeonggi", ["경기도", "경기"]),
    ("incheon", ["인천광역시", "인천시", "인천"]),
    ("busan", ["부산광역시", "부산시", "부산"]),
    ("daegu", ["대구광역시", "대구시", "대구"]),
    ("gwangju", ["광주광역시", "광주시", "광주"]),
    ("daejeon", ["대전광역시", "대전시", "대전"]),
    ("ulsan", ["울산광역시", "울산시", "울산"]),
    ("sejong", ["세종특별자치시", "세종시", "세종"]),
    ("gangwon", ["강원특별자치도", "강원도", "강원"]),
    ("chungbuk", ["충청북도", "충북"]),
    ("chungnam", ["충청남도", "충남"]),
    ("jeonbuk", ["전북특별자치도", "전라북도특별자치도", "전라북도", "전북"]),
    ("jeonnam", ["전라남도", "전남"]),
    ("gyeongbuk", ["경상북도", "경북"]),
    ("gyeongnam", ["경상남도", "경남"]),
    ("jeju", ["제주특별자치도", "제주도", "제주"]),
]

# 시·군·구 이름만 적힌 주소를 찾기 위한 표 (광역시·도별)
CITY = {
    "seoul": ["종로구", "용산구", "성동구", "광진구", "동대문구", "중랑구", "성북구", "강북구", "도봉구", "노원구",
              "은평구", "서대문구", "마포구", "양천구", "강서구", "구로구", "금천구", "영등포구", "동작구",
              "관악구", "서초구", "강남구", "송파구", "강동구"],
    "busan": ["해운대구", "부산진구", "동래구", "사하구", "금정구", "연제구", "수영구", "사상구", "기장군", "영도구"],
    "daegu": ["수성구", "달서구", "달성군"],
    "incheon": ["부평구", "계양구", "남동구", "미추홀구", "연수구"],
    "daejeon": ["유성구", "대덕구"],
    "ulsan": ["울주군"],
    "gyeonggi": ["수원시", "성남시", "의정부시", "안양시", "부천시", "광명시", "평택시", "동두천시", "안산시", "고양시",
                 "과천시", "구리시", "남양주시", "오산시", "시흥시", "군포시", "의왕시", "하남시", "용인시", "파주시",
                 "이천시", "안성시", "김포시", "화성시", "양주시", "포천시", "여주시", "연천군", "가평군", "양평군",
                 "화성군"],
    "gangwon": ["춘천시", "원주시", "강릉시", "동해시", "태백시", "속초시", "삼척시", "홍천군", "횡성군", "영월군",
                "평창군", "정선군", "철원군", "화천군", "양구군", "인제군", "양양군"],
    "chungbuk": ["청주시", "충주시", "제천시", "보은군", "옥천군", "영동군", "증평군", "진천군", "음성군", "단양군"],
    "chungnam": ["천안시", "공주시", "보령시", "아산시", "서산시", "논산시", "계룡시", "당진시", "금산군", "부여군",
                 "서천군", "청양군", "홍성군", "예산군", "태안군"],
    "jeonbuk": ["전주시", "군산시", "익산시", "정읍시", "남원시", "김제시", "완주군", "진안군", "무주군", "장수군",
                "임실군", "순창군", "고창군", "부안군"],
    "jeonnam": ["목포시", "여수시", "순천시", "나주시", "광양시", "담양군", "곡성군", "구례군", "고흥군", "보성군",
                "화순군", "장흥군", "강진군", "해남군", "영암군", "무안군", "함평군", "영광군", "장성군", "완도군",
                "진도군", "신안군"],
    "gyeongbuk": ["포항시", "경주시", "김천시", "안동시", "구미시", "영주시", "영천시", "상주시", "문경시", "경산시",
                  "군위군", "의성군", "청송군", "영양군", "영덕군", "청도군", "고령군", "성주군", "칠곡군", "예천군",
                  "봉화군", "울진군", "울릉군"],
    "gyeongnam": ["창원시", "진주시", "통영시", "사천시", "김해시", "밀양시", "거제시", "양산시", "의령군", "함안군",
                  "창녕군", "남해군", "하동군", "산청군", "함양군", "거창군", "합천군", "마산시"],
    "jeju": ["제주시", "서귀포시"],
}
# 동 이름 정도만 적힌 주소를 위한 보조 표 (발견된 것만)
ALIAS = {
    "전라북보": "jeonbuk", "역촌동": "seoul", "창2동": "seoul", "일산3동": "gyeonggi",
    "서신동": "jeonbuk", "완도읍": "jeonnam", "여의대방로": "seoul", "구월2동": "incheon",
    "대명4동": "daegu", "월평동": "daejeon", "마곡중앙로": "seoul", "광산구": "gwangju",
    "매탄3동": "gyeonggi", "안양동안": "gyeonggi", "중": "seoul", "충주": "chungbuk",
}
GWANGJU_DISTRICTS = ("동구", "서구", "남구", "북구", "광산구")
CITY2REG = {}
for _reg, _cities in CITY.items():
    for _c in _cities:
        CITY2REG[_c] = _reg
CITY_BY_LEN = sorted(CITY2REG.items(), key=lambda kv: -len(kv[0]))


def classify(address):
    a = (address or "").strip()
    a = re.sub(r"^\[?\d{5}\]?\s*", "", a)
    if not a:
        return ""
    # 2026년 데이터의 통합 명칭 '전남광주통합특별시' — 구 이름이면 광주, 시·군 이름이면 전남
    for mp in ("전남광주통합특별시", "전남광주특별시", "전남광주"):
        if a.startswith(mp):
            rest = a[len(mp):].strip()
            tok = rest.split(" ")[0] if rest else ""
            for d in GWANGJU_DISTRICTS:
                if tok.startswith(d):
                    return "gwangju"
            return "jeonnam"
    # '광주시' + 광주광역시 구 이름이면 광주광역시, 아니면 경기 광주시
    if a.startswith("광주시"):
        rest = a[3:].strip()
        tok = rest.split(" ")[0] if rest else ""
        for d in GWANGJU_DISTRICTS:
            if tok.startswith(d):
                return "gwangju"
        return "gyeonggi"
    for reg, pats in PROV:
        for p in pats:
            if a.startswith(p):
                return reg
    tok = a.split(" ")[0]
    if tok in CITY2REG:
        return CITY2REG[tok]
    for name, reg in ALIAS.items():
        if a.startswith(name):
            return reg
    for name, reg in CITY_BY_LEN:
        if a.startswith(name):
            return reg
    return ""


def build_url(key, page_no, num_rows):
    if "%" in key:
        encoded = key  # 이미 URL 인코딩된 키
    else:
        encoded = urllib.parse.quote(key, safe="")
    return (API_URL + "?serviceKey=" + encoded + "&pageNo=" + str(page_no)
            + "&numOfRows=" + str(num_rows) + "&type=json")


def fetch_page(key, page_no, num_rows, retries=4):
    url = build_url(key, page_no, num_rows)
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = resp.read()
            data = json.loads(body.decode("utf-8"))
            header = data.get("response", {}).get("header", {})
            code = str(header.get("resultCode", ""))
            if code != "200":
                raise RuntimeError("API resultCode " + code + " " + str(header.get("resultMsg", "")))
            return data.get("response", {}).get("body", {})
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError("page " + str(page_no) + " 실패: " + type(last).__name__ + " " + str(last)[:200])


def fetch_all(key, sleep_s):
    first = fetch_page(key, 1, PAGE_SIZE)
    total = int(first.get("totalCount") or 0)
    items_all = list(first.get("items") or [])
    pages = (total + PAGE_SIZE - 1) // PAGE_SIZE
    print("API totalCount:", total, "/ pages:", pages)
    for p in range(2, pages + 1):
        if sleep_s:
            time.sleep(sleep_s)
        body = fetch_page(key, p, PAGE_SIZE)
        items_all.extend(list(body.get("items") or []))
        if p % 10 == 0 or p == pages:
            print("  fetched page", p, "->", len(items_all))
    if len(items_all) > total:
        items_all = items_all[:total]
    return total, items_all


def write_shards(out, items_all, total):
    open_values = {}
    for it in items_all:
        v = str(it.get("openYn", ""))
        open_values[v] = open_values.get(v, 0) + 1
    print("openYn values:", open_values)

    kept = [it for it in items_all if str(it.get("openYn", "")).upper() == "Y"]
    buckets = {}
    type_counts = {}
    for it in kept:
        name = (it.get("recuperationInstitutionName") or "").strip()
        type_name = (it.get("recuperationInstitutionAssortmentCodeName") or "").strip()
        addr = (it.get("address") or "").strip()
        zip_code = str(it.get("zipCode") or "").strip()
        if not name:
            continue
        rid = classify(addr) or "etc"
        buckets.setdefault(rid, []).append([name, type_name, addr, zip_code])
        type_counts[type_name] = type_counts.get(type_name, 0) + 1

    out = os.path.abspath(out)
    os.makedirs(out, exist_ok=True)
    for fn in os.listdir(out):
        if fn.endswith(".json") and fn != "meta.json":
            os.remove(os.path.join(out, fn))

    kst = datetime.timezone(datetime.timedelta(hours=9))
    updated = datetime.datetime.now(kst).strftime("%Y-%m-%d")
    regions_meta = []
    total_bytes = 0
    ordered = list(REGIONS)
    if buckets.get("etc"):
        ordered.append(("etc", "기타"))
    for rid, label in ordered:
        rows = buckets.get(rid, [])
        if not rows:
            continue
        rows.sort(key=lambda r: (r[2], r[0]))
        payload = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
        path = os.path.join(out, rid + ".json")
        with open(path, "w", encoding="utf-8") as f:
            f.write(payload)
        size = os.path.getsize(path)
        total_bytes += size
        regions_meta.append({"id": rid, "label": label, "count": len(rows), "bytes": size})
        print("  %-10s %7d곳 %8d bytes" % (rid, len(rows), size))

    meta = {
        "updatedAt": updated,
        "source": SOURCE,
        "totalCount": sum(r["count"] for r in regions_meta),
        "apiTotalCount": total,
        "regions": regions_meta,
    }
    with open(os.path.join(out, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, separators=(",", ":"))
    print("regions:", len(regions_meta), "total kept:", meta["totalCount"], "total bytes:", total_bytes)
    print("type counts:", json.dumps(dict(sorted(type_counts.items(), key=lambda kv: -kv[1])), ensure_ascii=False))
    return meta


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    default_out = os.path.join(os.path.dirname(here), "claim-helper", "data")
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=default_out)
    ap.add_argument("--sleep", type=float, default=0.1)
    ap.add_argument("--raw-dump", default="")
    ap.add_argument("--from-raw", default="", help="저장해 둔 API 응답을 다시 읽어 조각만 재생성")
    args = ap.parse_args()

    if args.from_raw:
        with open(args.from_raw, encoding="utf-8") as f:
            raw = json.load(f)
        total = int(raw.get("apiTotalCount") or 0)
        items_all = raw.get("items") or []
        print("from-raw:", len(items_all), "of", total)
    else:
        key = os.environ.get("DATA_GO_KR_SILSON24_KEY", "")
        if not key:
            print("DATA_GO_KR_SILSON24_KEY 환경 변수가 없습니다.", file=sys.stderr)
            return 2
        total, items_all = fetch_all(key, args.sleep)
        print("fetched:", len(items_all), "of", total)
        if args.raw_dump:
            os.makedirs(os.path.dirname(os.path.abspath(args.raw_dump)), exist_ok=True)
            with open(args.raw_dump, "w", encoding="utf-8") as f:
                json.dump({"apiTotalCount": total, "items": items_all}, f, ensure_ascii=False)

    write_shards(args.out, items_all, total)
    return 0


if __name__ == "__main__":
    sys.exit(main())
