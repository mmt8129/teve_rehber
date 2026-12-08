from datetime import datetime
from zoneinfo import ZoneInfo
import re
from pathlib import Path
from bs4 import BeautifulSoup
import requests

FIREBASE_EPG_URL = "https://khoj-smart-default-rtdb.firebaseio.com/epg.json"
LINKS_FILE = Path(__file__).with_name("linkleri.txt")
TZ = ZoneInfo("Europe/Istanbul")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}

TURKISH_MONTHS = {
    1: "ocak", 2: "subat", 3: "mart", 4: "nisan",
    5: "mayis", 6: "haziran", 7: "temmuz", 8: "agustos",
    9: "eylul", 10: "ekim", 11: "kasim", 12: "aralik",
}

TURKISH_DAYS = {
    0: "pazartesi", 1: "sali", 2: "carsamba", 3: "persembe",
    4: "cuma", 5: "cumartesi", 6: "pazar",
}


def normalize_tr(text: str) -> str:
    repl = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosucgiosu")
    return re.sub(r"\s+", " ", text.translate(repl).lower()).strip()


def resolve_channel_key(url: str) -> str:
    slug = url.rstrip("/").split("/")[-1].lower()
    slug = re.sub(r"^(hd-|canli-|yayin-)", "", slug)
    slug = re.sub(r"-(izle|canli-yayin|hd)$", "", slug)
    compact = re.sub(r"[^a-z0-9]", "", slug)

    mapping = {
        "cnnturk": "CNNTURK",
        "haberturk": "HABERTURK",
        "trthaber": "TRTHABER",
        "trtbelgesel": "TRTBELGESEL",
        "tv4": "TV4",
        "tv360": "TV360",
        "360": "TV360",
        "teve2": "TEVE2",
        "dmax": "DMAX",
        "tlctv": "TLCTV",
        "tlc": "TLCTV",
        "kanal7": "KANAL7",
        "atv": "ATV",
        "nowtv": "NOWTV",
        "now": "NOWTV",
        "fox": "NOWTV",
        "beyaztv": "BEYAZTV",
        "beyaz": "BEYAZTV",
        "kanald": "KANALD",
        "startv": "STARTV",
        "star": "STARTV",
        "tv8": "TV8",
        "trt1": "TRT1",
        "showtv": "SHOWTV",
        "show": "SHOWTV",
        "ntv": "NTV",
        "flash tv": "FLASH TV",
        "tyt turk": "TYT TURK",
    }
    return mapping.get(compact, compact.upper())


def find_today_container(soup: BeautifulSoup):
    now = datetime.now(TZ)
    day_num = str(now.day)
    month_name = TURKISH_MONTHS[now.month]
    day_name = TURKISH_DAYS[now.weekday()]
    iso_date = now.strftime("%Y-%m-%d")
    dmy_dot = now.strftime("%d.%m.%Y")
    dmy_slash = now.strftime("%d/%m/%Y")

    # 1) Tarih/gün bilgisi taşıyan day* kutularını kontrol et
    day_boxes = soup.select("div#streaming div[class*='day'], div[class*='day']")
    for box in day_boxes:
        if not box.select("ul li"):
            continue
        blob = normalize_tr(" ".join([
            box.get("data-date", ""),
            box.get("data-day", ""),
            box.get("id", ""),
            " ".join(box.get("class", [])),
            box.get_text(" ", strip=True)[:80],
        ]))
        if (
            iso_date in blob
            or dmy_dot in blob
            or dmy_slash in blob
            or (day_num in re.findall(r"\b\d{1,2}\b", blob) and month_name in blob)
            or day_name in blob
        ):
            return box

    # 2) Bulunamazsa varsayılan day0'a düş
    return soup.select_one("div#streaming div.day0") or soup.select_one("div.day0")


def scrape_today_programs(url: str) -> list[dict[str, str]]:
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    resp.encoding = resp.apparent_encoding or "utf-8"

    soup = BeautifulSoup(resp.text, "html.parser")
    container = find_today_container(soup)
    if not container:
        return []

    programs: list[dict[str, str]] = []
    for li in container.select("ul li"):
        span = li.find("span")
        b = li.find("b")
        if not span or not b:
            continue
        time_str = re.sub(r"\s+", " ", span.get_text(strip=True))
        title_str = re.sub(r"\s+", " ", b.get_text(strip=True))
        if time_str and title_str:
            programs.append({"time": time_str, "title": title_str})
    return programs


def main() -> None:
    urls = [
        line.strip()
        for line in LINKS_FILE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]

    channels_payload: dict[str, dict[str, list[dict[str, str]]]] = {}
    for url in urls:
        key = resolve_channel_key(url)
        programs = scrape_today_programs(url)
        if programs:
            channels_payload[key] = {"programs": programs}
            print(f"[OK] {key}: {len(programs)} program")
        else:
            print(f"[WARN] {key}: program bulunamadi ({url})")

    payload = {"channels": channels_payload}
    put_resp = requests.put(FIREBASE_EPG_URL, json=payload, timeout=30)
    put_resp.raise_for_status()
    print(f"[DONE] Firebase guncellendi ({len(channels_payload)} kanal)")
    print(put_resp.status_code, put_resp.text[:200])


if __name__ == "__main__":
    main()
