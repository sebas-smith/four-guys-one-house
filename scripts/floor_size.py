"""A home's floor area in square feet (`sqft` on the listing), read from its live adverts.

check_live.py calls `read` on every live advert page it opens (so new homes get a size at once and every
home is looked at again each morning) and `pick` to settle on one figure for the home.

Two places say how big a home is:
1. The floorplan image, which nearly always prints the surveyed area ("Approx. gross internal area
   1437 Sq Ft. / 133.4 Sq M."). The image is read with OCR (rapidocr, a pip package with its own models), and a
   figure only counts when the plan gives it in both units and they agree: a misread digit fails that test.
   When the plan gives the gross internal area and a bigger total "including eaves and shed", the first is used.
2. The advert's own size box (Rightmove's "SIZE", OnTheMarket's and Zoopla's floor area, Foxtons' data). The agent
   types this in, and it is sometimes the plan's figure, sometimes rounded, sometimes plain wrong ("1 sq ft").

The plan wins when both are there (20 of 32 agreed on 23 Dec 2026; the rest were the box being off). Of 78 live
homes then, 42 had a box, 40 a readable plan, 50 one or the other; the rest give no size anywhere and stay without.
Each plan is read once: data/floorplans.json keeps {plan image address: sq ft, or 0 for "says nothing usable"}.

Usage: python scripts/floor_size.py <plan image address or file>...   prints what each plan says (for checking)
"""
import collections
import io
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEEN = ROOT / "data" / "floorplans.json"
LOW, HIGH = 400, 6000  # sq ft: anything outside is a mistyped box or a misread plan, not a 4-bed home
SQM = 10.764

STATED = {  # site -> where its advert page gives the size in sq ft
    "rightmove": [r'info-reel-SIZE-text"><p[^>]*>(\d[\d,]*) sq ft<', r'\\?"SIZE\\?",\\?"(\d[\d,]*) sq ft'],
    "onthemarket": [r'"minimumAreaSqFt":(\d+)'],
    "zoopla": [r'"name":"Floor size","value":"(\d[\d,]*) sq\. ft"', r'floorArea\\?":\{\\?"label\\?":\\?"(\d[\d,]*) sq\. ft'],
    "foxtons": [r'"floorArea":(\d+)'],  # the advert's own comes first in the page data, before the similar homes'
}


def site_of(url):
    return re.sub(r"^(www|search)\.", "", url.split("/")[2]).split(".")[0]


def stated(url, html):
    """The size in the advert's own size box, in sq ft, or None."""
    for rx in STATED.get(site_of(url), []):
        m = re.search(rx, html)
        if m:
            n = int(m.group(1).replace(",", ""))
            return n if LOW <= n <= HIGH else None
    return None


def plans(url, html):
    """The addresses of this advert's own floorplan images (not those of the "similar homes" on the page)."""
    site = site_of(url)
    own = (re.search(r"/(?:properties|details)/(\d+)", url) or [None, ""])[1]
    html = html.replace("\\/", "/").replace("\\u002F", "/")
    if site == "rightmove":
        found = [m.group(0) for m in re.finditer(r"https://media\.rightmove\.co\.uk/property-floorplan/\w+/(\d+)/\w+\.(?:png|jpe?g|gif)", html) if m.group(1) == own]
    elif site == "onthemarket":
        found = re.findall(r'"original":"(https://media\.onthemarket\.com/properties/%s/\d+/floor-plan-\d+-original\.\w+)"' % re.escape(own), html) if own else []
    elif site == "zoopla":
        m = re.search(r'floorPlan\\?":\{\\?"image\\?":\[(.*?)\]', html)
        found = ["https://lc.zoocdn.com/" + f for f in re.findall(r'filename\\?":\\?"(\w+\.(?:png|jpe?g|gif))', m.group(1), re.I)] if m else []
    elif site == "foxtons":
        found = re.findall(r'"floorplan":\{"id":\d+,"src":"(https://[^"]+\.(?:png|jpe?g))"', html)
    else:
        found = []
    return list(dict.fromkeys(found))[:3]


_NUM = r"(\d{1,2}[,. ]?\d{3}(?:\.\d+)?|\d{2,3}(?:\.\d+)?)"
_FT = re.compile(_NUM + r"\s*(?:sq\.?\s*f(?:ee)?t|sqft|ft2|ft²|square\s*f(?:ee|oo)t)", re.I)
_M = re.compile(_NUM + r"\s*(?:sq\.?\s*m|m2|m²|square\s*met)", re.I)
_GIA = re.compile(r"gross\s*internal\s*area", re.I)
_FLOOR = re.compile(r"approx(?:imate|\.)?\s*floor\s*area", re.I)
_WHOLE = re.compile(r"total|gross|overall", re.I)


def _num(s):
    s = s.replace(" ", "")
    if re.fullmatch(r"\d{1,2}[,.]\d{3}", s):  # "1,304", or "1.304" where the comma was read as a dot
        s = s.replace(",", "").replace(".", "")
    return float(s.replace(",", ""))


def plan_says(text):
    """The home's sq ft from the words on a floorplan, or None.

    Only figures the plan gives in both units count (sq ft within 0.6% of sq m x 10.764). The biggest of them is
    the whole home, except that a figure right after "gross internal area" is used instead when it is at least
    70% of the biggest: then the bigger one is that area plus eaves, a shed or a garage. A plan that only gives
    each floor's own area ("Approximate floor area 987 sq.ft" under each floor, no total) is added up."""
    ms = [_num(x) for x in _M.findall(text)]

    def sure(f):
        return LOW <= f <= HIGH and any(abs(f - m * SQM) <= max(3, 0.006 * f) for m in ms)
    good = [_num(m.group(1)) for m in _FT.finditer(text) if sure(_num(m.group(1)))]
    if len(_FLOOR.findall(text)) >= 2 and not _WHOLE.search(text):
        floors = [_num(m.group(1)) for m in _FT.finditer(text) if any(abs(_num(m.group(1)) - m2 * SQM) <= 3 for m2 in ms)]
        return round(sum(floors)) if len(floors) >= 2 and LOW <= sum(floors) <= HIGH else None
    if not good:
        return None
    for g in _GIA.finditer(text):
        after = _FT.search(text, g.end(), g.end() + 60)
        if after and sure(_num(after.group(1))) and _num(after.group(1)) >= 0.7 * max(good):
            return round(_num(after.group(1)))
    return round(max(good))


_ocr = None


def words(image_bytes):
    """Every piece of text on an image, in reading order, joined with " | ". Raises ImportError with no OCR installed."""
    global _ocr
    import numpy
    from PIL import Image
    from rapidocr_onnxruntime import RapidOCR
    _ocr = _ocr or RapidOCR()
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    k = 1800 / max(img.size)  # the small print reads best at about this size
    if k > 1.15 or k < 0.6:
        img = img.resize((int(img.width * k), int(img.height * k)), Image.LANCZOS)
    found, _ = _ocr(numpy.array(img))
    return " | ".join(x[1] for x in found or [])


_seen = None
_no_ocr = False


def plan_size(plan_url):
    """Sq ft printed on a floorplan image, or None. Read once: the answer is kept in data/floorplans.json.
    A plan that couldn't be downloaded is tried again next time."""
    global _seen, _no_ocr
    if _seen is None:
        _seen = json.load(open(SEEN, encoding="utf-8")) if SEEN.exists() else {}
    if plan_url in _seen:
        return _seen[plan_url] or None
    if _no_ocr:
        return None
    try:
        from curl_cffi import requests
        r = requests.get(plan_url, impersonate="chrome", timeout=30)
        if r.status_code != 200 or len(r.content) < 2000:
            return None
    except ImportError:
        return None
    except Exception as e:  # noqa: BLE001 - the network: try again another day
        print(f"  skip plan {plan_url}: {e}"[:150])
        return None
    try:
        size = plan_says(words(r.content))
    except ImportError as e:
        _no_ocr = True
        print(f"  floorplans not read: {e} (pip install rapidocr-onnxruntime pillow)")
        return None
    except Exception as e:  # noqa: BLE001 - not an image we can open (a PDF, a broken file): it won't be next time either
        print(f"  can't read plan {plan_url}: {e}"[:150])
        size = None
    _seen[plan_url] = size or 0
    return size


def save():
    """Write down the plans read in this run (call once, at the end)."""
    if _seen is not None:
        json.dump(_seen, open(SEEN, "w", encoding="utf-8"), indent=0, ensure_ascii=False, sort_keys=True)


def read(url, html):
    """What one live advert says: ("plan", sq ft), ("box", sq ft) or None."""
    for p in plans(url, html):
        size = plan_size(p)
        if size:
            return ("plan", size)
    size = stated(url, html)
    return ("box", size) if size else None


def pick(said):
    """One size for a home from what its adverts said: plans before size boxes; then the figure most of them give;
    on a tie the smaller (two plans of one house usually differ by the eaves)."""
    said = [s for s in said if s]
    for kind in ("plan", "box"):
        sizes = [n for k, n in said if k == kind]
        if sizes:
            count = collections.Counter(sizes)
            return min(sizes, key=lambda n: (-count[n], n))
    return None


if __name__ == "__main__":
    from curl_cffi import requests
    for arg in sys.argv[1:]:
        data = requests.get(arg, impersonate="chrome", timeout=30).content if arg.startswith("http") else Path(arg).read_bytes()
        text = words(data)
        print(arg, "->", plan_says(text), "\n  ", text.encode("ascii", "replace").decode()[:1500])
