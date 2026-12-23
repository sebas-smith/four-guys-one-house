"""Add the nearest station and walking time to each home.

Usage: python scripts/stations.py [--all] [--file listings.json]

Takes the position from the home's advert (the portal's map pin) when one can be read, else looks up its street on OpenStreetMap (Nominatim, at most one request a second, cached in
data/geo.json) and measures the straight-line distance to every station in data/stations.json.
Walking time assumes 80 m a minute and streets 30% longer than a straight line. The street's
position is saved as `loc` ([lat, lon]) for the map. Only homes without a station or a position
are done unless --all is given; a station the sweep gave is kept.
"""
import datetime as dt
import json
import math
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from ingest_alerts import street as street_of  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LISTINGS = ROOT / "data" / "listings.json"
STATIONS = ROOT / "data" / "stations.json"
GEO = ROOT / "data" / "geo.json"
VIEWBOX = "-0.32,51.52,-0.08,51.37"  # SW and W London to Shepherd's Bush: west, north, east, south
UA = "four-guys-one-house/1.0 (github.com/sebas-smith/four-guys-one-house)"
RETRY_DAYS = 7  # a street Nominatim couldn't find is looked up again after this many days


def nominatim(q):
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
        {"q": q, "format": "json", "limit": 5, "countrycodes": "gb", "viewbox": VIEWBOX, "bounded": 1})
    time.sleep(1.1)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=20) as r:
        return [[float(x["lat"]), float(x["lon"])] for x in json.load(r)]


def metres(a, b):
    dlat, dlon = math.radians(b[0] - a[0]), math.radians(b[1] - a[1])
    h = math.sin(dlat / 2) ** 2 + math.cos(math.radians(a[0])) * math.cos(math.radians(b[0])) * math.sin(dlon / 2) ** 2
    return 6371000 * 2 * math.asin(math.sqrt(h))


def stale(value):
    """True when a cache entry needs looking up: missing, or a miss (its date) older than RETRY_DAYS."""
    if isinstance(value, list):
        return False
    return not value or value < (dt.date.today() - dt.timedelta(days=RETRY_DAYS)).isoformat()


def locate(home, geo):
    """(lat, lon) of the home's street, closest to its area's centre when the name is ambiguous.

    Misses are cached as the date they were tried, so they're retried a week later rather than never.
    """
    street, area = street_of(home.get("title")), (home.get("area") or "").split("/")[0].strip()
    if not street:
        return None
    if not area:  # "Davis Road, Acton": the place after the street, so it isn't matched to a Davis Road in Chessington
        area = next((p.strip() for p in (home.get("title") or "").split(",")[1:]
                     if p.strip() and not re.search(r"\blondon\b|\d", p, re.I)), "")
    # The postcode district from the title, else from an advert link (Foxtons: /sw12/), pins the street down
    pc = re.search(r"\b(SW|SE|NW|KT|SM|CR|W)\d{1,2}\b", home.get("title") or "") or next(
        (m for u in home.get("links") or [] for m in [re.search(r"(?<=[/-])(sw|se|nw|kt|sm|cr|w)\d{1,2}(?=[/-])", u)] if m), None)
    key = f"{street}|{pc.group(0) if pc else area}".lower()
    today = dt.date.today().isoformat()
    if stale(geo.get(key)):
        centre_key = f"|{area}".lower()
        if area and stale(geo.get(centre_key)):
            hits = nominatim(f"{area}, London")
            geo[centre_key] = hits[0] if hits else today
        # OpenStreetMap often keeps the apostrophe the advert drops: "Kings Avenue" is "King's Avenue"
        names = [street] + ([re.sub(r"^(\w+)s\b", r"\1's", street)] if re.match(r"^\w+s\b", street) else [])
        hits = [h for n in names for h in nominatim(f"{n}, {pc.group(0) if pc else area}, London")] or nominatim(f"{street}, London")
        centre = geo.get(centre_key) if isinstance(geo.get(centre_key), list) else None
        if hits and centre:
            best = min(hits, key=lambda p: metres(p, centre))
            # a same-named street across London isn't this one: treat it as not found
            geo[key] = best if metres(best, centre) < 3000 else today
        else:
            geo[key] = hits[0] if hits else today
    return geo[key] if isinstance(geo[key], list) else None


def from_advert(home):
    """[lat, lon] read from the home's first readable advert (portals put the pin in the page), or None.

    More exact than looking up the street, and works when the title has no street OpenStreetMap knows
    ("High Street, SW18" is "Wandsworth High Street" there; "Boundaries Mansions"; "Tooting Bec, SW17 7NE")."""
    try:
        from check_live import available, blocked, coords, fetch, furnishing, move_in, photo
    except ImportError:  # curl_cffi not installed: street lookup only
        return None
    down = set(home.get("down") or [])
    for url in [u for u in home.get("links") or [] if u not in down][:4]:
        code, _, html = fetch(url)
        if code == 200 and not blocked(html):
            # while the page is open: a new home's furnishing, so it doesn't wait for the morning check
            if not home.get("furnished") and furnishing(url, html):
                home["furnished"] = furnishing(url, html)
            if not home.get("available") and available(url, html):  # and its move-in date
                home["available"] = move_in([available(url, html)])
            if not home.get("photo") and photo(url, html):  # and its photo
                home["photo"] = photo(url, html)
            if not home.get("sqft") and not home.get("no_size"):  # and its floor size (floor_size.py)
                import floor_size
                size = floor_size.pick([floor_size.read(url, html)])
                if size:
                    home["sqft"] = size
            where = coords(url, html)
            if where:
                return where
    return None


def main(redo, path=LISTINGS):
    listings = json.load(open(path, encoding="utf-8"))
    stations = json.load(open(STATIONS, encoding="utf-8"))
    geo = json.load(open(GEO, encoding="utf-8")) if GEO.exists() else {}
    geo = {k: v for k, v in geo.items() if v is not None}  # old misses were cached forever as null
    done = 0
    try:
        for home in listings:
            if home.get("station") and home.get("loc") and not redo:
                continue
            # a home already placed (e.g. by hand) keeps its position; else the advert's pin, else the street
            where = (home.get("loc") if not redo else None) or (from_advert(home) if home.get("status") != "gone" else None) \
                or locate(home, geo)
            if not where:
                continue
            home["loc"] = where  # for the map and commute times
            if home.get("station") and not redo:  # the sweep's station stands; only the position was missing
                continue
            s = min(stations, key=lambda s: metres(where, (s["lat"], s["lon"])))
            walk = round(metres(where, (s["lat"], s["lon"])) * 1.3 / 80)
            home["station"] = {"name": s["name"], "kind": s["kind"], "walk": max(walk, 1)}
            done += 1
        out = rule_out_south(listings)
    finally:
        json.dump(geo, open(GEO, "w", encoding="utf-8"), indent=0, sort_keys=True)
        if "floor_size" in sys.modules and path == LISTINGS:  # floorplans read for new homes (from_advert)
            sys.modules["floor_size"].save()
        json.dump(listings, open(path, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(f"stations added to {done} homes; {sum(1 for h in listings if not h.get('station'))} without one; "
          f"{out} ruled out as south of Earlsfield")


def rule_out_south(listings):
    """Rule out live homes placed south of Earlsfield (bar Tooting and Balham): search_area.south_out.

    Runs every time, after the sweep merge, so a sweep saying such a home is live can't bring it back."""
    from search_area import south_out
    n = 0
    for home in listings:
        if home.get("status") in ("gone", "no", "shortlist", "viewing", "applied") or not home.get("loc") \
                or not south_out(home["loc"]):
            continue
        home["status"], home["ruled_out"] = "no", "south of Earlsfield"
        note = "Ruled out: south of Earlsfield, outside the search area."
        if note not in home.setdefault("notes", []):
            home["notes"].append(note)
        n += 1
    return n


if __name__ == "__main__":
    args = sys.argv[1:]
    main("--all" in args, Path(args[args.index("--file") + 1]) if "--file" in args else LISTINGS)
