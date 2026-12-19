"""Add new homes straight from agents' own listings, for agents that keep some homes off the portals or put
them on their own website first, and record what each agent says about its own adverts.

Usage: python scripts/agent_feeds.py [--dry-run] [--only winkworth,kfh] [--ids-out FILE]

Marsh & Parsons: its search page carries every listing's data (rent, beds, status, map point), so we
read its London 4-bed lettings and keep homes inside the drawn area (search_area.py) at our rents.
A home already on the list (same advert, or same_home on another site) gets the link added instead.

Winkworth, Foxtons, KFH, Dexters, Savills, Douglas & Gordon, James Anderson: each reader below returns every
4+ bed let at about our rents that the agent's website shows, live or taken (let, let agreed, under offer),
with its map point. feed() then, for homes inside the drawn area:
- a live advert not on the list is linked to the home it matches (same_home, and within NEAR metres when
  both have a position), or added as a new home;
- a taken advert is only linked, and only to a listed home with the same street, beds and rent;
- data/agent_status.json gets what the agent says about each advert on the list. check_live.py reads it: a
  home its own agent calls taken goes off the list whatever the portals still show. --ids-out appends the
  ids of homes whose agent newly says taken, so the workflow can check them straight away.
A site that can't be read is reported and skipped, and not tried again for RETRY_MINUTES (the Action runs every
10 minutes until one succeeds); once it has failed for FAIL_DAYS the run exits 1 so the Action shows it.
Hamptons, John D Wood, Chestertons and Jacksons sit behind a browser check and can't be read from here.
"""
import datetime
import html as htmllib
import json
import math
import re
import sys
import time

from curl_cffi import CurlHttpVersion, requests

from check_live import AGENT_STATUS, FEED_SITES, TAKEN_DAYS, advert_key, fetch, name, verdict
from ingest_alerts import LISTINGS, excluded, MAX_RENT, MIN_BEDS, MIN_RENT, area_from, merge_price, record_price, same_home, street
from search_area import inside

NEAR = 600  # metres: an agent's advert further than this from a listed home isn't that home, whatever the street
# (not tighter: a listed home's position is sometimes only its street's middle; Carnwath Road was 380 m out)
RETRY_MINUTES, FAIL_DAYS = 170, 2
PIN = 60  # metres: with no street name to compare, the same beds and rent this close is the same home
LOW, HIGH = MIN_RENT - 50, MAX_RENT + 50  # what the readers return; feed() applies the exact limits

MP_SEARCH = "https://www.marshandparsons.co.uk/properties-to-rent/london/4-bedroom/?minPrice={}&maxPrice={}&page={}"
MP_ADVERT = "https://www.marshandparsons.co.uk/properties-to-rent/london/property/{}/{}/"


def weekly(pcm):
    return round(pcm * 12 / 52)


def monthly(pw):
    """M&P only gives whole-pound weekly rents: £1,154 pw is £5,000.67, which the agent means as £5,000."""
    pcm = pw * 52 / 12
    near = round(pcm / 50) * 50
    return near if abs(pcm - near) <= 5 else round(pcm)


def marsh_and_parsons():
    """Live M&P lettings in the area as (id, url, title, rent pcm, beds, baths)."""
    homes, page = [], 1
    while page <= 10:
        html = requests.get(MP_SEARCH.format(weekly(MIN_RENT) - 10, weekly(MAX_RENT) + 10, page), impersonate="chrome", timeout=40).text
        start = html.find("properties: {")
        if start < 0:
            raise RuntimeError("Marsh & Parsons search page has changed: no 'properties:' data")
        blob, _ = json.JSONDecoder().raw_decode(html, start + len("properties: "))
        for p in blob.get("data", []):
            rps = p.get("rawRPSData", {})
            lng, lat = (p.get("geoJSONPoint") or {}).get("coordinates", (0, 0))
            if rps.get("InternalLettingStatus") != "To Let" or p.get("redTag") or not rps.get("MarketedOnInternet"):
                continue
            if not inside(lat, lng):
                continue
            pid = (p.get("RPSID") or "").replace("rps_mpa-", "")
            rent = monthly(p["WeeklyRent"]) if p.get("WeeklyRent") else None
            title = f"{p.get('publicTitle', '').strip()}, {p.get('firstPostcodePart', '')}".strip(", ")
            homes.append((pid, MP_ADVERT.format(pid, p.get("slug", "")), title, rent, int(p.get("Bedrooms") or 0) or None, int(rps.get("Bathrooms") or 0) or None))
        if not blob.get("next_page_url"):
            break
        page += 1
    return homes


def marsh_and_parsons_feed(listings, today, added):
    known = " ".join(u for r in listings for u in r.get("links", []) + [r.get("url") or ""])
    for pid, url, title, rent, beds, baths in marsh_and_parsons():
        if f"/property/{pid}/" in known:
            continue
        if not rent or not MIN_RENT <= rent <= MAX_RENT or (beds or 0) < MIN_BEDS or excluded(title, url):
            continue
        dup = same_home(listings, title, rent, beds, baths, [url])
        if dup:
            dup.setdefault("links", []).append(url)
            merge_price(dup, rent, f"Marsh & Parsons {today}", today, "marshandparsons")
            added.append(f"{url} linked to existing {dup['id']}")
            continue
        listings.append({
            "id": f"marshandparsons-{pid}", "title": title, "area": area_from(title), "rent": rent, "beds": beds,
            "baths": baths, "available": "", "sharers": "unknown", "status": "new", "url": url, "links": [url],
            "source": "agent", "added": today,
            "added_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "notes": [f"From the Marsh & Parsons website on {today}."],
        })
        record_price(listings[-1], rent, today, "marshandparsons")
        added.append(f"marshandparsons-{pid} {title} £{rent}")


def get(url, **kw):
    """The page's text; one retry on a network error."""
    for attempt in (1, 2):
        try:
            return requests.get(url, impersonate="chrome", timeout=60, **kw).text
        except requests.RequestsError:
            if attempt == 2:
                raise
            time.sleep(3)


TAKEN_WORDS = {"under offer", "let agreed", "let", "let stc", "let agreed stc", "let subject to contract", "taken", "reserved"}
LIVE_WORDS = {"to let", "available", "new instruction", "new", "reduced", "price reduced", "for rent", "to rent"}


def state(label, blank="unknown"):
    """'live', 'taken' or 'unknown' from an agent's own status words; `blank` for no label at all (on sites where
    a live advert has none). Only whole labels we know: an unfamiliar one ("Short Let", "Unavailable") must never
    take a home off the list or vouch for it."""
    words = re.sub(r"\s+", " ", (label or "").strip().lower())
    if not words:
        return blank
    return "taken" if words in TAKEN_WORDS else "live" if words in LIVE_WORDS else "unknown"


def winkworth(wanted):
    """One page holds every 4+ bed let, with status and map point, as JSON after "initialData":."""
    page = get("https://www.winkworth.co.uk/properties/to-let?bedroomsFrom=4&pageSize=1000")
    start = page.find('"initialData":{"items":[')
    if start < 0:
        raise RuntimeError("Winkworth search page has changed: no 'initialData' list")
    data, _ = json.JSONDecoder().raw_decode(page, start + len('"initialData":'))
    if len(data["items"]) < data.get("totalItems", 0):
        raise RuntimeError(f"Winkworth gave {len(data['items'])} of {data['totalItems']} homes")
    rows = []
    for p in data["items"]:
        rent, at, where = round((p.get("price") or {}).get("perMonth") or 0), p.get("coordinates") or {}, p.get("address") or {}
        if (p.get("bedrooms") or 0) < MIN_BEDS or not LOW <= rent <= HIGH or not at.get("lat") or p.get("shortLetLabel"):
            continue
        pic = (p.get("image") or {}).get("src")
        rows.append({"site": "winkworth", "id": p["id"], "url": "https://www.winkworth.co.uk" + p["url"],
                     "title": ", ".join(filter(None, [where.get("streetAddress"), where.get("city"), where.get("postcode")])),
                     "rent": rent, "beds": p["bedrooms"], "baths": p.get("bathrooms") or None, "lat": at["lat"], "lng": at["lng"],
                     "state": state(p.get("status")), "label": p.get("status") or "",
                     "photo": "https://www.winkworth.co.uk" + pic if pic and pic.startswith("/") else None})
    return rows


def foxtons(wanted):
    """Search pages of 20 with the data in __NEXT_DATA__ (price_from/price_to are weekly). The list doesn't say
    whether a home is let (Foxtons leaves let adverts up), so each advert in the area is opened: check_live's
    verdict reads its webPublishStatus."""
    rows, page, total = {}, 1, None
    while page <= 15:
        text = get(f"https://www.foxtons.co.uk/properties-to-rent/london?bedrooms_from={MIN_BEDS}&price_from={weekly(LOW)}&price_to={weekly(HIGH)}&page={page}")
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', text, re.S)
        data = m and json.loads(m.group(1)).get("props", {}).get("pageProps", {}).get("pageData", {}).get("data")
        if not data or "total" not in data:
            raise RuntimeError("Foxtons search page has changed: no listings in __NEXT_DATA__")
        total = data["total"]
        for p in data["data"]:
            at, ref = p.get("location") or {}, p.get("propertyReference")
            if not ref or not at.get("lat") or not p.get("pricePcm") or (p.get("bedrooms") or 0) < MIN_BEDS:
                continue
            road = re.sub(r",?\s*LONDON\b", "", p.get("streetName") or "", flags=re.I).title()
            road = re.sub(r"\b([A-Za-z]{1,2}\d{1,2}[A-Za-z]?)$", lambda x: x.group(1).upper(), road.strip(" ,"))
            rows[ref] = {"site": "foxtons", "id": ref, "url": f"https://www.foxtons.co.uk/properties-to-rent/{(p.get('postcodeShort') or '').lower()}/{ref}",
                         "title": road, "rent": round(p["pricePcm"]), "beds": p["bedrooms"], "baths": p.get("bathrooms") or None,
                         "lat": at["lat"], "lng": at["lon"], "state": "taken" if p.get("isRecentLet") or p.get("isUnderOffer") else "live",
                         "label": "Under offer" if p.get("isUnderOffer") else "Let" if p.get("isRecentLet") else "", "photo": None}
        if not data["data"] or page * 20 >= total:
            break
        page += 1
        time.sleep(0.5)
    for r in rows.values():
        if r["state"] == "live" and wanted(r["lat"], r["lng"]):
            said = verdict(r["url"], *fetch(r["url"]))
            r["state"], r["label"] = {"let": ("taken", "Let"), "removed": ("taken", "Taken down"), "live": ("live", "")}.get(said, ("unknown", ""))
            time.sleep(0.5)
    return list(rows.values())


def page_of(url, pause=0.5):
    """The response for one page after a pause; one retry on a network error."""
    time.sleep(pause)
    try:
        return requests.get(url, impersonate="chrome", timeout=40)
    except Exception:
        time.sleep(3)
        return requests.get(url, impersonate="chrome", timeout=40)


def street_title(parts):
    """'Wadham Road', 'Putney', 'London', 'SW15 2LS' -> 'Wadham Road, Putney, SW15'."""
    parts = [p.strip() for p in parts if p and p.strip() and p.strip().lower() != "london"]
    if parts and re.fullmatch(r"[A-Z]{1,2}\d[A-Z\d]?( \d[A-Z]{2})?", parts[-1].upper()):
        parts[-1] = parts[-1].upper().split()[0]
    return ", ".join(dict.fromkeys(parts))


SAV_SEARCH = "https://search.savills.com/list/property-to-rent/england/london{}?Bedrooms=GRS_B_4&Currency=GBP&Period=Month&MinPrice={}&MaxPrice={}"


def savills(wanted):
    """Savills: the London (location Id_46000) 4+ bed lettings search at our rents carries every advert's data in __NEXT_DATA__
    (about 2 pages of 16, under-offer and let ones included). Price is monthly (weekly rents arrive as pw*52/12). Its firewall
    answers 202 with an empty page after about 20 quick requests, so pages are 1.5 s apart and an unreadable page is an error."""
    homes, page, last = [], 1, 1
    while page <= min(last, 15):
        r = page_of(SAV_SEARCH.format(f"/page/{page}" if page > 1 else "", LOW, HIGH), pause=1.5 if page > 1 else 0)
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', r.text, re.S)
        if r.status_code != 200 or not m:
            raise RuntimeError(f"Savills page {page} could not be read (HTTP {r.status_code}, no __NEXT_DATA__; firewall?)")
        try:
            redux = json.loads(m.group(1))["props"]["initialReduxState"]
            pages = redux["listPage"]["pageMap"]
            here = pages[str(page)]  # the page asked for; a "?Page=N" query is ignored, only the /page/N path works
            last, ids = here["paging"]["last"], here["results"]["Properties"]
            props = redux["properties"]
        except (KeyError, StopIteration, ValueError) as e:
            raise RuntimeError(f"Savills search page has changed: {e!r}")
        for pid in ids:
            p = props.get(pid)
            if any(h["id"] == (p or {}).get("ExternalPropertyIDFormatted") for h in homes):
                continue
            try:
                rent, beds = monthly(p["Price"] * 12 / 52), int(p["Bedrooms"] or 0)
                if beds < MIN_BEDS or not LOW <= rent <= HIGH:
                    continue
                label = p.get("PropertyStatusFlagTranslation") or ("Let" if p.get("IsLet") else "")
                gallery = p.get("ImagesGallery") or p.get("PropertyCardImagesGallery") or [{}]  # _l_gal is the large photo
                homes.append({"site": "savills", "id": p["ExternalPropertyIDFormatted"],
                              "url": f"https://search.savills.com/property-detail/{p['ExternalPropertyIDFormatted']}",
                              "title": street_title([p.get("AddressLine1", "")] + p.get("AddressLine2", "").split(",")), "rent": rent,
                              "beds": beds, "baths": int(p["Bathrooms"]) if p.get("Bathrooms") else None,
                              "lat": float(p["Latitude"]), "lng": float(p["Longitude"]),
                              "state": "taken" if p.get("IsLet") else state(label, "live"), "label": label,
                              "photo": gallery[0].get("ImageUrl_L") or gallery[0].get("ImageUrl_M")})
            except (KeyError, TypeError, ValueError):
                continue
        page += 1
    return homes


DG_SEARCH = "https://www.douglasandgordon.com/rent/list/anywhere/houses-and-flats/4-bedrooms/"
DG_LABELS = {"let": "Let", "u/o": "Under offer", "let agreed": "Let agreed"}


def douglas_gordon(wanted):
    """Douglas & Gordon: the server-rendered 4+ bed lettings list (one page, about 10 cards, let and under-offer ones included)
    gives beds, baths, rent and the label (data-property-type 'let' / 'u/o'); the map point is read from each matching advert."""
    homes, url, seen = [], DG_SEARCH, set()
    for _ in range(10):
        page = page_of(url, pause=0 if url == DG_SEARCH else 0.5).text
        cards = re.split(r'<li class="type-lbl"', re.sub(r"<script.*?</script>|<style.*?</style>", "", page, flags=re.S))[1:]
        if url == DG_SEARCH and not cards and "Widen your search" not in page:
            raise RuntimeError("Douglas & Gordon list page has changed: no property cards")
        for c in cards:
            m = re.search(r'href="(/rent/property-details/(\d+)/[^"]+)"', c)
            if not m or m.group(2) in seen:
                continue
            seen.add(m.group(2))
            text = re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", c)))
            beds, baths = re.search(r"(\d+) Bedrooms?", text), re.search(r"(\d+) Bathrooms?", text)
            price = re.search(r"£\s*([\d,]+)\s*(pcm|pw)", text)
            if not beds or not price or int(beds.group(1)) < MIN_BEDS:
                continue
            rent = int(price.group(1).replace(",", ""))
            rent = monthly(rent) if price.group(2) == "pw" else rent
            if not LOW <= rent <= HIGH:
                continue
            kind = re.search(r'data-property-type="([^"]*)"', c).group(1).lower() if 'data-property-type="' in c else ""
            label = DG_LABELS.get(kind) or next(iter(re.findall(r"\b(Let agreed|Under offer|Let)\b", text.split(beds.group(0))[0])), "")
            title = re.search(r'<span class="sr-only">([^<]+)</span>', c)
            img = re.search(r'<img[^>]+?(?:data-)?src="(https://storage\.douglasandgordon\.com/[^"]+)"', c)
            try:
                d = page_of("https://www.douglasandgordon.com" + m.group(1)).text
                geo = re.search(r'"latitude":\s*([-\d.]+),\s*"longitude":\s*([-\d.]+)', d) or re.search(r"lat:\s*([-\d.]+),\s*lng:\s*([-\d.]+)", d)
                lat, lng = float(geo.group(1)), float(geo.group(2))
            except Exception:
                continue
            img = re.search(r'og:image" content="(https://[^"]+)"', d) or img  # 900x506 there, 400x300 on the card
            homes.append({"site": "douglasandgordon", "id": m.group(2), "url": "https://www.douglasandgordon.com" + m.group(1),
                          "title": htmllib.unescape(title.group(1)).strip() if title else m.group(1).split("/")[-2], "rent": rent,
                          "beds": int(beds.group(1)), "baths": int(baths.group(1)) if baths else None, "lat": lat, "lng": lng,
                          "state": state(label, "live"), "label": label,
                          "photo": img.group(1) if img else None})
        nxt = re.search(r'<a[^>]+href="([^"]*[?&]page=\d+[^"]*)"[^>]*(?:rel="next"|aria-label="Next)', page)
        if not nxt:
            break
        url = htmllib.unescape(nxt.group(1))
        url = url if url.startswith("http") else "https://www.douglasandgordon.com" + url
    return homes


JA_SEARCH = "https://jamesanderson.co.uk/properties/to-rent/price-from-{}-to-{}/{}-beds"


def james_anderson(wanted):
    """James Anderson (Putney, Barnes, Sheen, Mortlake): a Next.js site whose lettings search, filtered in the path
    (price before beds), streams each card's data (address, availability To Let / Let / Let Agreed, beds, price pcm, map pin)
    in self.__next_f chunks. Let homes stay listed, so they come back as taken. About 2 pages of 11, highest rent first."""
    homes, seen, page = [], set(), 1
    while page <= 10:
        url = JA_SEARCH.format(LOW, HIGH, MIN_BEDS) + (f"/page/{page}" if page > 1 else "")
        text = page_of(url, pause=0 if page == 1 else 0.5).text
        chunks = re.findall(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)', text)
        if not chunks:
            raise RuntimeError("James Anderson search page has changed: no __next_f data")
        data = "".join(json.loads(c) for c in chunks)
        props = []
        for m in re.finditer(r'"property":\{"address"', data):
            try:
                props.append(json.JSONDecoder().raw_decode(data, m.start() + len('"property":'))[0])
            except ValueError:
                continue
        if page == 1 and not props and '"department"' in data:
            raise RuntimeError("James Anderson search page has changed: cards found but none readable")
        new = [p for p in props if p.get("slug") not in seen]
        for p in new:
            seen.add(p.get("slug"))
            try:
                price = float(p["price"])
                rent = monthly(price) if re.search(r"pw|week", p.get("formattedPrice") or "", re.I) else round(price)
                beds = int(p["bedrooms"] or 0)
                if beds < MIN_BEDS or not LOW <= rent <= HIGH or p.get("department") != "residential-lettings":
                    continue
                label = p.get("availability") or ""
                homes.append({"site": "jamesanderson", "id": p["slug"], "url": f"https://jamesanderson.co.uk/property-to-rent/{p['slug']}",
                              "title": street_title(p["address"].split(",")), "rent": rent, "beds": beds,
                              "baths": int(p["bathrooms"]) if p.get("bathrooms") else None,
                              "lat": float(p["latitude"]), "lng": float(p["longitude"]),
                              "state": state(label, "live"), "label": label,
                              "photo": (p.get("featuredImage") or {}).get("url") or None})
            except (KeyError, TypeError, ValueError):
                continue
        if not new or f"/page/{page + 1}" not in text:
            break
        page += 1
    return homes


def polite(url, **kw):
    """GET after a polite pause, with one retry (3 s later) on a network error or a 429/5xx answer."""
    for attempt in (0, 1):
        time.sleep(0.4 if not attempt else 3)
        try:
            r = requests.get(url, impersonate="chrome", timeout=40, **kw)
        except Exception:
            if attempt:
                raise
            continue
        if r.status_code < 429 or attempt:
            return r


def mostly_read(site, failed, tried):
    """A few unreadable adverts are skipped, but if many fail the list is incomplete and must not be trusted."""
    if failed > tried // 4:
        raise RuntimeError(f"{site}: {failed} of {tried} adverts could not be read (blocked or format changed)")


def kfh(wanted):
    """KFH: its sitemap lists every advert; lettings are /property-to-rent/<beds>-bedroom-.../ (studios have no number).
    For each 4+ bed slug, the Gatsby page-data.json has status ("To Let"/"Let Agreed"...), price + qualifier, beds, baths,
    map point and photos. wanted() is not used: the map point only comes with the page-data itself."""
    xml = polite("https://www.kfh.co.uk/properties.xml").text
    urls = [u for u in re.findall(r"<loc>([^<]+)</loc>", xml) if "/property-to-rent/" in u]
    if not urls:
        raise RuntimeError("KFH sitemap has changed: no /property-to-rent/ adverts in properties.xml")
    homes, failed, tried = [], 0, 0
    for url in urls:
        m = re.search(r"/property-to-rent/(\d+)-bedroom-[^/]*-(\d+)/?$", url)
        if not m or int(m.group(1)) < MIN_BEDS:
            continue
        tried += 1
        path = url.replace("https://www.kfh.co.uk", "").rstrip("/") + "/"
        try:
            p = polite(f"https://www.kfh.co.uk/page-data{path}page-data.json").json()["result"]["data"]["properties"]
            rent = monthly(p["price"]) if p.get("price_qualifier") == "pw" else round(p["price"])
            beds, status = int(p.get("bedroom") or 0), (p.get("status") or "").strip()
            if beds < MIN_BEDS or not LOW <= rent <= HIGH:
                continue
            photo = next((i.get("large_url") or i.get("srcUrl") for i in p.get("images") or [] if i.get("large_url") or i.get("srcUrl")), None)
            homes.append({"site": "kfh", "id": m.group(2), "url": url, "title": (p.get("display_address") or "").strip(), "rent": rent, "beds": beds,
                          "baths": int(p["bathroom"]) if p.get("bathroom") else None, "lat": float(p["latitude"]), "lng": float(p["longitude"]),
                          "state": state(status), "label": status, "photo": photo})
        except Exception:
            failed += 1
    mostly_read("KFH", failed, tried)
    return homes


DEX_FEED = "https://www.dexters.co.uk/property-lettings/4-bedroom-properties-{}to-rent-in-london-between-{}-and-{}?format=json&layout=locratingmap"


def dexters(wanted):
    """Dexters: the search's map feed gives every 4+ bed London home at our rents (id, map point, pcm, advert link); the
    "available-" search gives only those still to let, so the rest are taken. The feed has no beds, so the advert page
    is read for homes wanted() keeps: title, beds, baths, photo and the pink label after the rent ("Let"...).
    HTTP/1.1 only: HTTP/2 stalls on this site."""
    def feed(kind):
        try:
            rows = polite(DEX_FEED.format(kind, LOW, HIGH), http_version=CurlHttpVersion.V1_1).json()
        except ValueError:
            rows = None
        if not isinstance(rows, list) or not rows or "html" not in rows[0]:
            raise RuntimeError("Dexters map feed has changed: no markers")
        return {str(r["id"]): r for r in rows}

    every, available = feed(""), feed("available-")
    homes, failed, tried = [], 0, 0
    for pid, r in every.items():
        try:
            lat, lng = float(r["lat"]), float(r["lng"])
            if not wanted(lat, lng):
                continue
            tried += 1
            url = re.search(r'href="([^"]*/property-for-rent/[^"]*)"', r["html"]).group(1)
            page = polite(url, http_version=CurlHttpVersion.V1_1).text
            head = re.search(r'<h1 class="section-title">(.*?)<span class="address-area-post">(.*?)</span>', page, re.S)
            title = ", ".join(htmllib.unescape(re.sub(r"<[^>]+>", "", x)).strip() for x in head.groups()) if head else ""
            price = re.search(r'<span class="price">(.*?)</small>', page, re.S)
            label = re.search(r'class="text-pink">\s*([^<]+?)\s*<', price.group(1)) if price else None
            label = htmllib.unescape(label.group(1)) if label else ("To Let" if pid in available else "")
            pcm = re.search(r'data-price="(\d+)"', price.group(1) if price else r["html"])
            rent = int(pcm.group(1))
            beds = re.search(r'<li class="Bedrooms">\s*(\d+)', page)
            baths = re.search(r'<li class="Bathrooms">\s*(\d+)', page)
            if int(beds.group(1)) < MIN_BEDS or not LOW <= rent <= HIGH:
                continue
            photo = re.search(r'(https://[^"\' ]+/property_image\.[^"\' ]+/' + pid + r'/[^"\' ]+\.jpe?g)', page)
            # In the available search and not labelled let: live. Out of it and not labelled to let: taken.
            # Anything else contradicts itself, so it says nothing.
            said = state(label)
            how = ("unknown" if said == "taken" else "live") if pid in available else ("unknown" if said == "live" else "taken")
            homes.append({"site": "dexters", "id": pid, "url": url, "title": title, "rent": rent, "beds": int(beds.group(1)),
                          "baths": int(baths.group(1)) if baths else None, "lat": lat, "lng": lng, "state": how,
                          "label": label or "Let", "photo": photo.group(1) if photo else None})
        except Exception:
            failed += 1
    mostly_read("Dexters", failed, tried)
    return homes


# (site as in its adverts' address, reader)
READERS = [("winkworth", winkworth), ("foxtons", foxtons), ("kfh", kfh), ("dexters", dexters), ("savills", savills),
           ("douglasandgordon", douglas_gordon), ("jamesanderson", james_anderson)]


def metres(a, b):
    x = math.radians(b[1] - a[1]) * math.cos(math.radians((a[0] + b[0]) / 2))
    return 6371000 * math.hypot(x, math.radians(b[0] - a[0]))


def near(home, row):
    """False only when both have a position and they are more than NEAR metres apart."""
    return not home.get("loc") or metres(home["loc"], (row["lat"], row["lng"])) <= NEAR


def taken_twin(listings, row):
    """The listed home a taken advert is about: same street, beds, baths (when both say) and rent (within £50), and
    near it. None when two listed homes fit: better to leave both than to take the wrong one off."""
    road = street(row["title"])
    fits = [h for h in listings if road and h.get("status") not in ("gone", "no") and street(h.get("title")) == road
            and h.get("beds") == row["beds"] and h.get("rent") and abs(h["rent"] - row["rent"]) <= 50 and near(h, row)
            and not (row.get("baths") and h.get("baths") and abs(row["baths"] - h["baths"]) > 1)]  # sites count a WC differently
    return fits[0] if len(fits) == 1 else None


def pin_twin(listings, row):
    """For an advert or home with no street in its title ("Wimbledon Park Side" reads as an area): the one listed
    home with the same beds, baths within one and rent within £50 whose pin is within PIN metres."""
    road = street(row["title"])
    fits = [h for h in listings if h.get("status") != "gone" and h.get("loc") and h.get("beds") == row["beds"] and h.get("rent")
            and abs(h["rent"] - row["rent"]) <= 50 and not (road and street(h.get("title")))
            and not (row.get("baths") and h.get("baths") and abs(row["baths"] - h["baths"]) > 1)
            and metres(h["loc"], (row["lat"], row["lng"])) <= PIN]
    return fits[0] if len(fits) == 1 else None


def feed(listings, rows, status, today, added, newly_taken):
    """Put one agent's adverts (see the module docstring) on the list and in `status`."""
    fresh = []
    linked = {advert_key(u): h for h in listings for u in h.get("links", []) + [h.get("url") or ""] if u and advert_key(u)}
    for row in rows:
        key, site, url = advert_key(row["url"]), row["site"], row["url"]
        if not key:
            print(f"  no advert id in {url}: skipped")
            continue
        home, was = linked.get(key), status.get(key)
        if home and not home.get("links"):
            home["links"] = [home["url"]]
        if row["state"] == "unknown":  # the agent's word is no longer clear: what it said before no longer stands
            status.pop(key, None)
            continue
        if not home:
            if not inside(row["lat"], row["lng"]) or excluded(row["title"], url):
                continue
            if not MIN_RENT <= row["rent"] <= MAX_RENT or (row["beds"] or 0) < MIN_BEDS:
                continue
            if row["state"] == "taken":
                # Agents leave old lets up for months (Dexters, KFH). Only an advert first seen taken on or after the
                # day the home was listed can be about this letting, so every taken advert in the area is remembered.
                first = status.setdefault(key, ["taken", row["label"], today])[2]
                home = taken_twin([h for h in listings if (h.get("added") or "") <= first], row)
            else:
                home = same_home([h for h in listings if near(h, row)], row["title"], row["rent"], row["beds"], row["baths"], [url]) \
                    or pin_twin(listings, row)
            if home:
                if not home.get("links"):
                    home["links"] = [home["url"]] if home.get("url") else []
                home["links"].append(url)
                linked[key] = home
                added.append(f"{url} linked to existing {home['id']}" + (f" ({row['label']})" if row["state"] == "taken" else ""))
            elif row["state"] == "live":
                home = {"id": f"{site}-{row['id']}".lower(), "title": row["title"], "area": area_from(row["title"]), "rent": row["rent"],
                        "beds": row["beds"], "baths": row["baths"], "available": "", "sharers": "unknown", "status": "new", "url": url,
                        "links": [url], "source": "agent", "added": today,
                        "added_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
                        "notes": [f"From the {name(url)} website on {today}."], "loc": [row["lat"], row["lng"]]}
                if row.get("photo"):
                    home["photo"] = row["photo"]
                listings.append(home)
                linked[key] = home
                added.append(f"{home['id']} {row['title']} £{row['rent']}")
            else:
                continue
        if row["state"] == "live" and home.get("status") != "gone":
            if home["links"][-1] == url and len(home["links"]) > 1:
                merge_price(home, row["rent"], f"{name(url)} {today}", today, site)
            else:
                record_price(home, row["rent"], today, site)
        if site in FEED_SITES and row["state"] in ("live", "taken"):
            if row["state"] == "taken" and (not was or was[0] != "taken") and home.get("status") not in ("gone", "no"):
                fresh.append((home, site))
            status[key] = was if was and was[:2] == [row["state"], row["label"]] else [row["state"], row["label"], today]
    for home, site in fresh:  # not when that agent has another advert for the home live: an old advert of a relist
        keys = [advert_key(u) or "" for u in home["links"]]
        if not any(k.startswith(site + ":") and status.get(k, [""])[0] == "live" for k in keys) and home["id"] not in newly_taken:
            newly_taken.append(home["id"])


def main():
    args = sys.argv[1:]
    dry = "--dry-run" in args
    only = args[args.index("--only") + 1].lower().split(",") if "--only" in args else None
    listings = json.load(open(LISTINGS, encoding="utf-8"))
    status = json.load(open(AGENT_STATUS, encoding="utf-8")) if AGENT_STATUS.exists() else {}
    today = datetime.date.today().isoformat()
    added, newly_taken, failed = [], [], []
    now = datetime.datetime.now(datetime.timezone.utc)
    trouble = status.setdefault("_failed", {})  # site -> [day it first failed, when it was last tried]

    def resting(site):
        last = trouble.get(site)
        return bool(last) and not only and (now - datetime.datetime.fromisoformat(last[1])).total_seconds() < RETRY_MINUTES * 60

    def fail(site, label, e):
        trouble[site] = [trouble.get(site, [today])[0], now.isoformat(timespec="minutes")]
        failed.append(f"{label} (since {trouble[site][0]}): {e}"[:300])

    if (not only or "marshandparsons" in only) and not resting("marshandparsons"):
        try:
            marsh_and_parsons_feed(listings, today, added)
            trouble.pop("marshandparsons", None)
        except Exception as e:  # noqa: BLE001 - one agent's site being down mustn't stop the others
            fail("marshandparsons", "Marsh & Parsons", e)
    for site, reader in READERS:
        label = name(f"https://www.{site}.co.uk/")
        if only and site not in only or resting(site):
            continue
        try:
            rows = reader(inside)
            trouble.pop(site, None)
        except Exception as e:  # noqa: BLE001
            fail(site, label, e)
            continue
        # A fresh picture of this agent: adverts no longer on its list drop out, but a taken one is kept for
        # TAKEN_DAYS, since agents drop let adverts while a portal still shows them.
        seen = {advert_key(r["url"]) for r in rows}
        for key in [k for k in status if k.startswith(site + ":") and k not in seen]:
            if status[key][0] != "taken" or (datetime.date.today() - datetime.date.fromisoformat(status[key][2])).days > TAKEN_DAYS:
                del status[key]
        if site in FEED_SITES:
            status.setdefault("_read", {})[site] = today
        before = len(added)
        feed(listings, rows, status, today, added, newly_taken)
        here = [r for r in rows if inside(r["lat"], r["lng"])]
        print(f"{label}: {len(rows)} adverts read, {len(here)} in the area ({sum(r['state'] == 'live' for r in here)} live), {len(added) - before} added or linked")
    if not dry:
        json.dump(listings, open(LISTINGS, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        json.dump(status, open(AGENT_STATUS, "w", encoding="utf-8"), indent=1, ensure_ascii=False, sort_keys=True)
        if "--ids-out" in args and newly_taken:
            with open(args[args.index("--ids-out") + 1], "a", encoding="utf-8") as f:
                f.write("".join("\n" + i for i in newly_taken) + "\n")  # (the file may not end in a newline)
    print(f"added {len(added)} from agent sites; {len(newly_taken)} homes newly taken by their agent's word")
    for a in added:
        print("  +", a)
    for i in newly_taken:
        print("  taken:", i)
    for f in failed:
        print("  COULD NOT READ", f)
    if any((datetime.date.fromisoformat(today) - datetime.date.fromisoformat(first)).days >= FAIL_DAYS for first, _ in trouble.values()):
        sys.exit(1)


if __name__ == "__main__":
    main()
