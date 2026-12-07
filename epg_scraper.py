import re
from pathlib import Path
from bs4 import BeautifulSoup
import requests

FIREBASE_EPG_URL = "https://khoj-smart-default-rtdb.firebaseio.com/epg.json"
LINKS_FILE = Path(__file__).with_name("linkleri.txt")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}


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


def scrape_day0_programs(url: str) -> list[dict[str, str]]:
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    resp.encoding = resp.apparent_encoding or "utf-8"

    soup = BeautifulSoup(resp.text, "html.parser")
    day0 = soup.select_one("div#streaming div.day0") or soup.select_one("div.day0")
    if not day0:
        return []

    programs: list[dict[str, str]] = []
    for li in day0.select("ul li"):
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
        programs = scrape_day0_programs(url)
        if programs:
            channels_payload[key] = {"programs": programs}
            print(f"[OK] {key}: {len(programs)} program")
        else:
            print(f"[WARN] {key}: div.day0 program bulunamadi ({url})")

    payload = {"channels": channels_payload}
    put_resp = requests.put(FIREBASE_EPG_URL, json=payload, timeout=30)
    put_resp.raise_for_status()
    print(f"[DONE] Firebase guncellendi ({len(channels_payload)} kanal)")
    print(put_resp.status_code, put_resp.text[:200])


if __name__ == "__main__":
    main()
