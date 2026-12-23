"""Merge homes that are one house listed twice, by comparing their advert photos.

Usage: python scripts/photo_dupes.py [--dry-run] [--file listings.json]

ingest_alerts.same_home won't join two adverts on the same portal (a street often has several similar
homes at one price), so an agent's relist under a new advert number, or a second agent's advert,
arrives as a new home. This finds live pairs that could be one house: same beds (or one unknown), rent
within 8%, and the same street or positions within 250 m. Then it reads each advert's gallery
(Rightmove, OnTheMarket, Zoopla, OpenRent, Foxtons, or the page's og:image elsewhere) and compares
photos by difference hash, so a resized or recompressed copy of the same photo still matches.

- 3+ photos in common, or 2 when the smaller gallery has 4 or fewer: the same house, merged into the
  home added first (dedupe.absorb).
- Both galleries have 4+ photos and at most 1 in common (a shared street or building shot), on different
  streets: different houses, recorded in both homes' `not_same` so they're never compared or merged again.
- On the same street, different photos prove nothing: a second agent, or a relist, brings its own photo
  shoot (Colebrook Close was listed by three agents with three sets of photos). So a "tight twin" (same
  beds, rent within £50, same street within 200 m, or pins within 60 m when one advert has no street) is
  merged even though the photos differ or can't be read; a same-street pair further apart in rent is left
  undecided. To keep two such homes apart, put each id in the other's `not_same` by hand.
- A gallery that can't be read (Zoopla and OpenRent block GitHub): the photo from the alert email
  (`photos_seen`, saved by ingest_alerts.py) counts when it's near-identical to one of the other home's
  photos and the rents are within £50. One photo is never enough to call two homes different.
- Two agents' adverts for one home can share nothing a photo hash or a street name sees: Oakhill Court (Foxtons)
  and "Upper Richmond Road" (Dexters) were one flat with two photo shoots, two floorplan drawings and map pins
  720 m apart. So every live pair with the same beds, rent within 8% and pins within 1 km is looked at too, and
  merged on either of two facts (`fact_twin`): the rooms on their floorplans measure the same
  (floor_size.same_rooms, from data/rooms.json) and the two are with different agents (one firm with two such
  adverts live has two homes: the maisonettes of one estate measure the same), or their rents were changed on the same two or more
  days to the same figures (with the same baths). Either way the rents must now be within £50: flats stacked in
  one block measure the same too. No advert is opened for these far-apart pairs (only photos already read count). Different photos never mark such a far-apart pair different.
- Otherwise: left alone and tried again next run.

Hashes are cached per advert in data/photos.json, so each gallery is downloaded once.
"""
import datetime as dt
import io
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import floor_size  # noqa: E402
from check_live import blocked, fetch, site_of  # noqa: E402
from dedupe import absorb, apart  # noqa: E402
from ingest_alerts import LISTINGS, street  # noqa: E402
from stations import metres  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "photos.json"
MAX_PHOTOS = 12
NEAR_BITS = 8      # two 64-bit hashes this close are the same photo
SINGLE_BITS = 4    # stricter when one emailed photo is all we have (rent must also be within £50)
NEAR_METRES = 250
WIDE_METRES = 1000  # two agents' pins for one home can be this far apart (one pins the building, one the street)
RENT_GAP = 0.08


def gallery(url, html):
    """Up to MAX_PHOTOS small photo URLs from an advert page, one per photo, in page order."""
    html = html.replace("\\u002F", "/").replace("\\/", "/")
    site = site_of(url)
    # Rightmove and OnTheMarket: only this advert's own photos (a removed advert's page shows other homes
    # instead, and every page has a "similar homes" strip), and whatever the format (some galleries are .png).
    own = (re.search(r"/(?:properties|details)/(\d+)", url) or [None, ""])[1]
    if site == "rightmove":
        found = [f"https://media.rightmove.co.uk/dir/property-photo/{a}/{b}/{c}_max_476x317.{'png' if ext == 'png' else 'jpeg'}"
                 for a, b, c, ext in
                 re.findall(r"media\.rightmove\.co\.uk/(?:dir/)?property-photo/(\w+)/(\d+)/(\w+?)(?:_max_\d+x\d+)?\.(jpe?g|png)", html)
                 if b == own]
    elif site == "onthemarket":
        found = [f"https://media.onthemarket.com/properties/{p}/image-{n}-480x320.webp" for p, n in
                 re.findall(r"media\.onthemarket\.com/properties/(\d+/\d+)/image-(\d+)-", html)
                 if p.split("/")[0] == own]
        if not found:
            return []  # no photos of its own: never fall back to the page's og:image (another home's)
    elif site == "zoopla":
        found = [f"https://lid.zoocdn.com/u/480/360/{h}.jpg" for h in re.findall(r"lid\.zoocdn\.com/u/\d+/\d+/(\w{40})\.jpg", html)]
    elif site == "openrent":
        found = ["https://" + p for p in re.findall(r"//(imagescdn\.openrent\.co\.uk/listings/\d+/[\w-]+\.(?:jpe?g|JPG|png))", html)]
    elif site == "foxtons":
        found = [f"https://web-prod-page-assets.foxtons.co.uk/protog/{p}/w/480/{n}.jpg" for p, n in
                 re.findall(r"web-prod-page-assets\.foxtons\.co\.uk/protog/([\w/]+?)/w/\d+/([\w-]+)\.(?:jpg|webp)", html)]
    else:
        found = []
    if not found:
        m = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"|<meta[^>]+content="([^"]+)"[^>]+property="og:image"', html)
        pic = m and (m.group(1) or m.group(2))
        if pic and pic.startswith("https://") and not re.search(r"logo|share-graphic|placeholder|default", pic, re.I):
            found = [pic]
    return list(dict.fromkeys(found))[:MAX_PHOTOS]


def dhash(data):
    """64-bit difference hash of an image: each bit says whether a pixel is brighter than its right neighbour."""
    from PIL import Image
    img = Image.open(io.BytesIO(data)).convert("L").resize((9, 8), Image.LANCZOS)
    px = list(img.getdata())
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = bits << 1 | (px[row * 9 + col] > px[row * 9 + col + 1])
    return bits


_unread = set()


def advert_hashes(url, cache):
    """Hashes of an advert's photos (hex strings), or None when the page or its photos can't be read."""
    if url in cache:
        return cache[url]["hashes"]
    if url in _unread:
        return None
    code, _, html = fetch(url)
    if code != 200 or blocked(html):
        _unread.add(url)  # not asked for again in this run, however many pairs the home is in
        return None
    from curl_cffi import requests
    out = []
    _unread.add(url)  # (until its photos are read and kept, below)
    for pic in gallery(url, html):
        try:
            r = requests.get(pic, impersonate="chrome", timeout=20)
            if r.status_code == 200:
                out.append(f"{dhash(r.content):016x}")
        except Exception:  # noqa: BLE001 - a broken image is just skipped
            pass
        time.sleep(0.2)
    if not out:
        return None
    _unread.discard(url)
    cache[url] = {"read": dt.date.today().isoformat(), "hashes": out}
    time.sleep(0.5)
    return out


def home_hashes(home, cache):
    """Every photo hash across a home's live adverts (None when none could be read)."""
    down = set(home.get("down") or [])
    got = [advert_hashes(u, cache) for u in home.get("links") or [] if u not in down]
    got = [h for h in got if h]
    return list(dict.fromkeys(x for h in got for x in h)) if got else None


def image_hash(url, cache):
    """Hash of one photo (an alert email's, kept in `photos_seen`), cached as "img:<url>"; None if unreadable."""
    key = "img:" + url
    if key not in cache:
        from curl_cffi import requests
        try:
            r = requests.get(url, impersonate="chrome", timeout=20)
            if r.status_code != 200:
                return None
            cache[key] = {"read": dt.date.today().isoformat(), "hashes": [f"{dhash(r.content):016x}"]}
        except Exception:  # noqa: BLE001
            return None
    return cache[key]["hashes"][0]


def seen_hashes(home, cache):
    return [h for h in (image_hash(u, cache) for u in home.get("photos_seen") or []) if h]


def common(a, b, bits=NEAR_BITS):
    """How many photos of a have a near-identical photo in b."""
    bs = [int(x, 16) for x in b]
    return sum(any(bin(int(x, 16) ^ y).count("1") <= bits for y in bs) for x in a)


def judge(a, b):
    """'same', 'different' or None for two lists of photo hashes."""
    n, small = min(common(a, b), common(b, a)), min(len(a), len(b))
    if n >= 3 or (n >= 2 and small <= 4):
        return "same"
    if small >= 4 and n <= 1:
        return "different"
    return None


def candidates(listings):
    """Pairs of live homes that could be one house, earlier-added first."""
    live = [r for r in listings if r.get("status") not in ("gone", "no") and r.get("rent")]
    live.sort(key=lambda r: (r.get("added") or "", r["id"]))
    for i, a in enumerate(live):
        for b in live[i + 1:]:
            if apart(a, b):
                continue
            if a.get("beds") and b.get("beds") and a["beds"] != b["beds"]:
                continue
            if abs(a["rent"] - b["rent"]) > RENT_GAP * max(a["rent"], b["rent"]):
                continue
            sa, sb = street(a.get("title")), street(b.get("title"))
            gap = metres(a["loc"], b["loc"]) if a.get("loc") and b.get("loc") else None
            near = gap is not None and gap <= NEAR_METRES
            wide = gap is not None and gap <= WIDE_METRES and a.get("beds") and b.get("beds")
            if (sa and sa == sb) or near or vague_twin(a, b, sa, sb) or wide:
                yield a, b


def far(a, b):
    """A pair only compared because of the wide net: different (or no) streets and pins over NEAR_METRES apart."""
    sa, sb = street(a.get("title")), street(b.get("title"))
    return (not (sa and sa == sb) and bool(a.get("loc") and b.get("loc")) and metres(a["loc"], b["loc"]) > NEAR_METRES
            and not vague_twin(a, b, sa, sb))


def moves(home):
    """{date: new rent} for each day one of the home's adverts changed its rent (not its first appearance)."""
    last, out = {}, {}
    for day, rent, site in home.get("prices") or []:
        if site in last and abs(last[site] - rent) > 4:  # under £5 is weekly-conversion jitter
            out[day] = rent
        last[site] = rent
    return out


def fact_twin(a, b):
    """Why two homes are one whatever their photos say, or None: see the module docstring."""
    if not a.get("beds") or a["beds"] != b.get("beds"):
        return None
    down = set(a.get("down") or []) | set(b.get("down") or [])
    ra, rb = ([r for r in (floor_size.rooms_of(u) for u in h.get("links") or [] if u not in down) if r] for h in (a, b))
    if abs(a["rent"] - b["rent"]) > TWIN_RENT:
        return None  # flats stacked in one block measure the same too: the rents must agree as well
    # ... and so do the maisonettes of one estate (Ibsley Gardens and Alton Road, both let by Foxtons, 23 Dec): one firm
    # with two such adverts live has two homes. Rooms only count between two firms, both of them known.
    fa, fb = ({f for f in (floor_size.agent_of(u) for u in h.get("links") or [] if u not in down) if f} for h in (a, b))
    one_firm = any(x.startswith(y) or y.startswith(x) for x in fa for y in fb)
    if fa and fb and not one_firm and any(floor_size.same_rooms(x, y) for x in ra for y in rb):
        return "the rooms on their floorplans measure the same, and two agents have it"
    if a.get("baths") and a.get("baths") == b.get("baths"):
        ma, mb = moves(a), moves(b)
        if sum(day in mb and abs(ma[day] - mb[day]) <= TWIN_RENT for day in ma) >= 2:
            return "their rents were changed on the same days to the same figures"
    return None


VAGUE_DAYS = 14
TWIN_RENT = 50      # a tight twin's rents are this close,
TWIN_STREET_M = 200  # its pins this close when both adverts name the same street,
TWIN_PIN_M = 60     # and this close when one advert has no street at all ("Putney, London, SW15")


def tight_twin(a, b):
    """Two adverts so alike that they're one home even when the photos differ: see the module docstring."""
    if not a.get("beds") or a.get("beds") != b.get("beds") or abs(a["rent"] - b["rent"]) > TWIN_RENT:
        return False
    sa, sb = street(a.get("title")), street(b.get("title"))
    gap = metres(a["loc"], b["loc"]) if a.get("loc") and b.get("loc") else None
    if sa and sb:
        return sa == sb and (gap is None or gap <= TWIN_STREET_M)
    return gap is not None and gap <= TWIN_PIN_M


def district(home):
    """The postcode district in a home's title or advert links ("Putney, SW15" -> "sw15"), or ""."""
    text = " ".join([home.get("title") or ""] + [re.sub(r"^https?://[^/]+", "", u) for u in home.get("links") or []])
    m = re.search(r"\b(SW|SE|NW|W|N|E)(\d{1,2})[A-Z]?\b", text, re.I)
    return (m.group(1) + m.group(2)).lower() if m else ""


def vague_twin(a, b, sa, sb):
    """Two adverts that can't be matched by street or position because one is only "Putney, SW15" with no map pin
    we can read (an OpenRent listing also sent to Zoopla and OnTheMarket arrives as three such emails): same
    postcode district, rent within £50 and added within VAGUE_DAYS. Beds were already checked. Their photos
    still decide, as for every pair."""
    if (sa and sb) and (a.get("loc") and b.get("loc")):
        return False  # both have a street and a position: the street / distance rules above already said no
    if not district(a) or district(a) != district(b) or abs(a["rent"] - b["rent"]) > 50:
        return False
    try:
        gap = abs((dt.date.fromisoformat(a["added"][:10]) - dt.date.fromisoformat(b["added"][:10])).days)
    except (KeyError, TypeError, ValueError):
        return False
    return gap <= VAGUE_DAYS


def main(dry, path=LISTINGS):
    listings = json.load(open(path, encoding="utf-8"))
    cache = json.load(open(CACHE, encoding="utf-8")) if CACHE.exists() else {}
    merged, split, unsure, gone_ids = [], [], [], set()
    try:
        for a, b in list(candidates(listings)):
            if a["id"] in gone_ids or b["id"] in gone_ids:
                continue
            wide = far(a, b)
            if wide:
                # The wide net is hundreds of pairs: no advert is opened for it. Facts first, then only photos already
                # read for a nearer pair; such a pair is only ever merged, never marked different or reported.
                ha, hb = ([x for u in h.get("links") or [] if u in cache and u not in (h.get("down") or [])
                           for x in cache[u]["hashes"]] for h in (a, b))
                if not fact_twin(a, b) and not (ha and hb and judge(ha, hb) == "same"):
                    continue
            else:
                ha, hb = home_hashes(a, cache), home_hashes(b, cache)
            result = judge(ha, hb) if ha and hb else None
            if result is None and abs(a["rent"] - b["rent"]) <= 50:
                # a gallery GitHub can't open (Zoopla, OpenRent): the photo from the alert email, near-identical
                sa, sb = seen_hashes(a, cache), seen_hashes(b, cache)
                # (each home's email photo against the OTHER home's photos: against its own gallery it always matches)
                if (sa and common(sa, (hb or []) + sb, SINGLE_BITS)) or (sb and common(sb, (ha or []) + sa, SINGLE_BITS)):
                    result = "same"
            why = "by its photos"
            if result != "same" and tight_twin(a, b):
                result, why = "same", "same street, beds and rent (another agent's or a relisted advert)"
            elif result == "different" and street(a.get("title")) and street(a.get("title")) == street(b.get("title")):
                result = None  # same street, rents further apart: a different photo shoot proves nothing
            if result != "same":
                fact = fact_twin(a, b)
                if fact:
                    result, why = "same", fact
            label = f"{b['id']} ({b['title'][:35]}) / {a['id']} ({a['title'][:35]})"
            if result == "same":
                absorb(a, b, False)
                if not street(a.get("title")) and street(b.get("title")):  # "London SW17" + "Hereward Road"
                    a["title"] = b["title"]
                a.setdefault("notes", []).append(f"Same house as {b['id']}: {why}; merged ({dt.date.today():%d %b}).")
                gone_ids.add(b["id"])
                merged.append(label)
            elif result == "different":
                a["not_same"] = sorted(set(a.get("not_same", [])) | {b["id"]})
                b["not_same"] = sorted(set(b.get("not_same", [])) | {a["id"]})
                split.append(label)
            else:
                unsure.append(label + ("" if ha and hb else " (photos unreadable)"))
        listings = [r for r in listings if r["id"] not in gone_ids]
    finally:
        json.dump(cache, open(CACHE, "w", encoding="utf-8"), indent=0, sort_keys=True)
    if not dry:
        json.dump(listings, open(path, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    for title, rows in (("merged (same house)", merged), ("different houses", split), ("couldn't tell", unsure)):
        for row in rows:
            print(f"  {title}: {row}")
    print(f"photo check: {len(merged)} merged, {len(split)} marked different, {len(unsure)} couldn't tell")


if __name__ == "__main__":
    args = sys.argv[1:]
    main("--dry-run" in args, Path(args[args.index("--file") + 1]) if "--file" in args else LISTINGS)
