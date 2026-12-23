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

The same reading also keeps each plan's room measurements (data/rooms.json: per plan the rooms in metres, per
advert its plans and the agent's firm). Two agents' adverts for one home have different photos and differently drawn plans, but the
rooms measure the same: photo_dupes.py uses `rooms_of` and `same_rooms` to merge them.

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
ROOMS = ROOT / "data" / "rooms.json"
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


_SIDE = r"(\d{1,2}[.,]\d{1,2})\s*(m?)"
_ROOM_M = re.compile(_SIDE + r"\s*[x×X]\s*" + _SIDE + r"(?![\d'’′])")
_FEET = r"(\d{1,2})\s*['’′`]\s*(\d{1,2})?\s*(?:\"|”|″|'')?"
_ROOM_FT = re.compile(_FEET + r"\s*[x×X]\s*" + _FEET)


def rooms_on(text):
    """The rooms measured on a floorplan, each as [longer side, shorter side] in metres, biggest first.
    Metres when the plan gives them ("4.42m x 3.28m": at least one side must carry its "m"), else feet and inches."""
    metres = [(float(a.replace(",", ".")), float(b.replace(",", "."))) for a, am, b, bm in _ROOM_M.findall(text) if am or bm]
    feet = [((int(a) + int(ai or 0) / 12) * 0.3048, (int(b) + int(bi or 0) / 12) * 0.3048)
            for a, ai, b, bi in _ROOM_FT.findall(text) if int(ai or 0) < 12 and int(bi or 0) < 12]
    sides = metres if len(metres) >= 3 else feet
    return sorted(([round(max(s), 2), round(min(s), 2)] for s in sides if 1.2 <= min(s) and max(s) <= 12), reverse=True)


ROOM_GAP = 0.2  # metres: two agents measuring one room differ by about this much


def same_rooms(a, b):
    """True when two lists of rooms are one home measured twice: at least four rooms each, all but one of the
    shorter list found in the longer (each side within ROOM_GAP, a room used once), and no more than a few rooms
    of the longer left over (one plan may leave out the hall or the bathroom)."""
    small, big = sorted((a or [], b or []), key=len)
    if len(small) < 4 or len(small) < 0.6 * len(big):
        return False
    left, hits = list(big), 0
    for room in small:
        fits = [r for r in left if abs(r[0] - room[0]) <= ROOM_GAP and abs(r[1] - room[1]) <= ROOM_GAP]
        if fits:
            left.remove(min(fits, key=lambda r: abs(r[0] - room[0]) + abs(r[1] - room[1])))
            hits += 1
    return hits >= max(4, len(small) - 1)


_ocr = None


def words(image_bytes):
    """Every piece of text on an image, in reading order, joined with " | ". Raises ImportError with no OCR installed."""
    global _ocr
    import numpy
    from PIL import Image
    from rapidocr_onnxruntime import RapidOCR
    _ocr = _ocr or RapidOCR()
    img = Image.open(io.BytesIO(image_bytes))
    if img.mode in ("RGBA", "LA", "P"):  # a see-through plan is black on nothing: put it on white
        img = img.convert("RGBA")
        white = Image.new("RGBA", img.size, "white")
        white.alpha_composite(img)
        img = white
    img = img.convert("RGB")
    k = 1800 / max(img.size)  # the small print reads best at about this size
    if k > 1.15 or k < 0.6:
        img = img.resize((int(img.width * k), int(img.height * k)), Image.LANCZOS)
    found, _ = _ocr(numpy.array(img))
    return " | ".join(x[1] for x in found or [])


_seen = None
_rooms = None
_no_ocr = False


def _load():
    global _seen, _rooms
    if _seen is None:
        _seen = json.load(open(SEEN, encoding="utf-8")) if SEEN.exists() else {}
        _rooms = json.load(open(ROOMS, encoding="utf-8")) if ROOMS.exists() else {}
        for key in ("plans", "adverts", "agents"):
            _rooms.setdefault(key, {})


def plan_size(plan_url):
    """Sq ft printed on a floorplan image, or None. Read once: the answer is kept in data/floorplans.json.
    A plan that couldn't be downloaded is tried again next time."""
    global _no_ocr
    _load()
    known = _seen.get(plan_url) or None  # a size read before the rooms were kept: still good if this reading fails
    if plan_url in _seen and plan_url in _rooms["plans"]:
        return known
    if _no_ocr:
        return known
    try:
        from curl_cffi import requests
        r = requests.get(plan_url, impersonate="chrome", timeout=30)
        if r.status_code != 200 or len(r.content) < 2000:
            return known
    except ImportError:
        return known
    except Exception as e:  # noqa: BLE001 - the network: try again another day
        print(f"  skip plan {plan_url}: {e}"[:150])
        return known
    rooms = []
    try:
        text = words(r.content)
        size, rooms = plan_says(text), rooms_on(text)
    except ImportError as e:
        _no_ocr = True
        print(f"  floorplans not read: {e} (pip install rapidocr-onnxruntime pillow)")
        return known
    except Exception as e:  # noqa: BLE001 - not an image we can open (a PDF, a broken file): it won't be next time either
        print(f"  can't read plan {plan_url}: {e}"[:150])
        size = None
    size = size or known
    _seen[plan_url] = size or 0
    _rooms["plans"][plan_url] = rooms
    return size


def save():
    """Write down the plans read in this run (call once, at the end)."""
    if _seen is not None:
        json.dump(_seen, open(SEEN, "w", encoding="utf-8"), indent=0, ensure_ascii=False, sort_keys=True)
        json.dump(_rooms, open(ROOMS, "w", encoding="utf-8"), separators=(",", ":"), ensure_ascii=False, sort_keys=True)


def read(url, html):
    """What one live advert says: ("plan", sq ft), ("box", sq ft) or None."""
    found = plans(url, html)
    sizes = [plan_size(p) for p in found]  # every plan is read: each also gives its rooms
    _load()
    if found:
        _rooms["adverts"][url] = found
    if agent(url, html):
        _rooms["agents"][url] = agent(url, html)
    for size in sizes:
        if size:
            return ("plan", size)
    size = stated(url, html)
    return ("box", size) if size else None


def agent(url, html):
    """The letting agent's firm on a Rightmove or OnTheMarket advert, lower case letters only ("foxtons"), or ""."""
    site = site_of(url)
    m = (re.search(r'href="/estate-agents/agent/([^/"]+)/', html) if site == "rightmove"
         else re.search(r'"companyName":"([^"]+)"', html) if site == "onthemarket" else None)
    name = re.sub(r"\\u0026(?:amp;)?|&amp;|\band\b|lettings|[^a-z]", "", m.group(1).lower().replace("-", " ")) if m else ""
    return name


def agent_of(url):
    """The firm read off an advert before (see `agent`); for an agent's own website, its name ("foxtons.co.uk" -> "foxtons")."""
    _load()
    host = re.sub(r"^https?://(?:www\.)?", "", url).split("/")[0]
    if site_of(url) in ("rightmove", "onthemarket"):
        return _rooms["agents"].get(url, "")
    name = "" if re.search(r"zoopla|openrent", host) else host.split(".")[0]
    return {"kfh": "kinleighfolkardhayward", "marshandparsons": "marshparsons", "douglasandgordon": "douglasgordon"}.get(name, name)


def rooms_of(url):
    """The rooms on an advert's floorplans (all its plans together: one image a floor is common), or [].
    A plan the advert carries twice counts once."""
    _load()
    lists = {json.dumps(_rooms["plans"].get(p, [])) for p in _rooms["adverts"].get(url, [])}
    return sorted((r for rooms in lists for r in json.loads(rooms)), reverse=True)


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
        print(arg, "->", plan_says(text), rooms_on(text), "\n  ", text.encode("ascii", "replace").decode()[:1500])
