"""Download one openly licensed Wikimedia Commons photo per dish, and record the credits."""
import json
import re
import time
from html import unescape
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "apps/web/public/assets/food"
AGENT = {"User-Agent": "TwiggyGenieImageFetch/1.0 (student project)"}


def get(url: str) -> bytes:
    with urlopen(Request(url, headers=AGENT), timeout=30) as response:
        return response.read()


def find(dish: str) -> dict | None:
    query = urlencode({
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
        "gsrsearch": f"{dish} filetype:bitmap", "gsrlimit": 10, "prop": "imageinfo",
        "iiprop": "url|mime|extmetadata", "iiurlwidth": 500})
    data = json.loads(get("https://commons.wikimedia.org/w/api.php?" + query))
    pages = data.get("query", {}).get("pages", {}).values()
    for page in sorted(pages, key=lambda p: p["index"]):
        info = page["imageinfo"][0]
        licence = info["extmetadata"].get("LicenseShortName", {}).get("value", "")
        if info["mime"] == "image/jpeg" and licence.startswith(("CC0", "CC BY", "Public domain")):
            return info
    return None


def main() -> None:
    rows = json.loads((ROOT / "data/source/dishes.json").read_text(encoding="utf-8"))
    rows = rows if isinstance(rows, list) else rows["dishes"]
    names = sorted({re.sub(r"\s*\(.*?\)", "", r.get("name") or r["dish_name"]).strip()
                    for r in rows})
    OUT.mkdir(parents=True, exist_ok=True)
    for name in names:
        target = OUT / (name.lower().replace(" ", "-") + ".jpg")
        if target.exists():
            continue
        try:
            info = find(name)
            if info is None:
                print("No photo found:", name)
                continue
            target.write_bytes(get(info["thumburl"]))
            meta = info["extmetadata"]
            author = unescape(re.sub(r"<[^>]+>", "", meta.get("Artist", {}).get("value", "Unknown")))
            with (OUT / "CREDITS.txt").open("a", encoding="utf-8") as credits:
                credits.write(f"{target.name} | {' '.join(author.split())} | "
                              f"{meta['LicenseShortName']['value']} | {info['descriptionurl']}\n")
            print("Saved:", target.name)
        except (OSError, KeyError, ValueError) as error:
            print("Failed:", name, error)
        time.sleep(1)


if __name__ == "__main__":
    main()
