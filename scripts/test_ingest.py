"""Offline checks for the email parser. Run: python scripts/test_ingest.py"""
import datetime
import email
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import ingest_alerts as ia  # noqa: E402

SAMPLE = """From: Rightmove <alerts@rightmove.co.uk>
Subject: 2 new properties match your search
Content-Type: text/html; charset=utf-8

<table>
<tr><td><a href="https://www.rightmove.co.uk/properties/171234567?utm_source=alert">View</a></td>
<td>Elsenham Street, Southfields, London SW18</td><td>&pound;4,200 pcm</td><td>4 bedroom terraced house</td></tr>
<tr><td><a href="https://www.rightmove.co.uk/properties/171234999#/?channel=RES_LET">View</a></td>
<td>Tiny Road, Balham SW12</td><td>&pound;2,100 pcm</td><td>2 bedroom flat</td></tr>
</table>
Forwarded: https://www.zoopla.co.uk/to-rent/details/74512345/ Garratt Lane, Earlsfield SW18 &pound;950 pw 4 bed
"""


def sweep_links():
    """A sweep row that bundles another home's adverts, or a second Rightmove advert at another price, leaves them off."""
    import csv
    import json
    import tempfile
    import merge_sweep as ms
    home = {"id": "openrent-1", "title": "Firstway", "rent": 3800, "beds": 4, "baths": 2, "status": "new", "notes": [],
            "links": ["https://www.openrent.co.uk/1234567", "https://www.rightmove.co.uk/properties/11"]}
    other = {"id": "foxtons-1", "title": "Firstway", "rent": 4000, "beds": 4, "baths": 2, "status": "new", "notes": [],
             "links": ["https://www.onthemarket.com/details/22/"]}
    row = {"id": "openrent-1", "address_or_area": "Firstway", "area": "Raynes Park", "monthly_rent_gbp": "3800", "bedrooms": "4",
           "bathrooms": "2", "availability": "", "status": "live", "first_seen": "", "sharer_suitability": "", "checked_at": "2026-10-25",
           "listing_urls": "https://www.openrent.co.uk/1234567|https://www.onthemarket.com/details/22/|https://www.kfh.co.uk/x-52503/"}
    with tempfile.TemporaryDirectory() as d:
        ms.LISTINGS = Path(d) / "listings.json"
        src = Path(d) / "sweep.csv"

        def run(rows, homes):
            json.dump(homes, open(ms.LISTINGS, "w", encoding="utf-8"))
            with open(src, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(rows)
            ms.main(src, False, path=ms.LISTINGS)  # never the real data/listings.json
            return {r["id"]: r for r in json.load(open(ms.LISTINGS, encoding="utf-8"))}

        out = run([row], [home, other])
        assert out["openrent-1"]["links"] == home["links"] + ["https://www.kfh.co.uk/x-52503/"], out["openrent-1"]["links"]
        assert out["foxtons-1"]["links"] == other["links"]
        relist = dict(row, listing_urls="https://www.openrent.co.uk/1234567|https://www.rightmove.co.uk/properties/12")
        assert "https://www.rightmove.co.uk/properties/12" in run([relist], [home])["openrent-1"]["links"]
        # optional furnished column fills a home that has none; a live row for a held home vouches for it
        held = dict(home, off_market={"why": "Taken down on Rightmove; OpenRent advert not checked yet", "unconfirmed": True}, unconfirmed="2026-10-24")
        got = run([dict(row, furnished="Part furnished")], [held])["openrent-1"]
        assert got["furnished"] == "part" and got["sweep_live"] == "2026-10-25" and "off_market" not in got and "unconfirmed" not in got, got
        assert run([dict(row, furnished="Furnished")], [dict(home, furnished="unfurnished")])["openrent-1"]["furnished"] == "unfurnished"
        cheaper = dict(relist, monthly_rent_gbp="3500")
        assert "https://www.rightmove.co.uk/properties/12" not in run([cheaper], [home])["openrent-1"]["links"]


EMAILS = Path(__file__).resolve().parent.parent / "tests" / "emails"
# Real emails from the bot inbox, 27 Oct 2026: (portal id, rent, beds, title)
EXPECTED = {
    "openrent_hammersmith": [("openrent", "3088555", 4800, 5, "Claybrook Road, W6")],
    "zoopla_price_reduced": [("zoopla", "74524542", 4999, 4, "Gaskarth Road, London SW12"),
                             ("zoopla", "74510179", 4500, 4, "Prothero Road, Fulham SW6"),
                             ("zoopla", "74424488", 4000, 4, "Tremadoc Road, Clapham SW4"),
                             ("zoopla", "74416902", 4000, 4, "Brayburne Avenue, London SW4"),
                             ("zoopla", "74314978", 4500, 4, "Overstone Road, Hammersmith W6")],
    "zoopla_new": [("zoopla", "74612934", 4147, 4, "Ivy Crescent, Chiswick W4"),
                   ("zoopla", "74609220", 4700, 4, "Cornford Grove, Balham, SW12"),  # weekly price only: £1,084.62
                   ("zoopla", "70603417", 4500, 4, "Bloemfontein Avenue W12"),
                   ("zoopla", "74604845", 3750, 5, "Fairway, London SW20")],
    "rightmove": [("rightmove", "94757757", 3450, 4, "Arcadian Place, London, SW18"),
                  ("rightmove", "94760382", 4700, 4, "Cornford Grove, Balham, London, SW12")],
    "onthemarket_new": [("onthemarket", "19039243", 3500, 4, "Hebdon Road, Tooting Bec, London, SW17")],
    "onthemarket_reduced": [("onthemarket", "20408114", 4750, 4, "St. Ann's Park Road London SW18")],
    # Details sit before each link here; the first card once took the second's (27 Oct)
    "onthemarket_in_your_area": [("onthemarket", "19773630", 3450, 5, "Yelverton Road, Battersea, SW11"),
                                 ("onthemarket", "20375538", 4500, 4, "Chartfield Avenue, London, SW15")],
}


def load(name):
    return email.message_from_binary_file(open(EMAILS / f"{name}.eml", "rb"))


def fixtures():
    """Parse the saved alert emails offline; newsletters add nothing and don't count as failures."""
    ia.resolve = lambda url: None  # never touch the network
    for name, want in EXPECTED.items():
        raw, _ = ia.body_text(load(name))
        found = ia.find_listings(raw)
        pos = sorted(found.values())
        for portal, pid, rent, beds, title in want:
            p = found[(portal, pid)]
            got = ia.details_near(raw, p, next((q for q in pos if q > p), None), max((q for q in pos if q < p), default=None))
            assert got == (rent, beds, title), (name, pid, got)
        if name == "zoopla_new":
            assert len(found) == 10, found
    for name in EXPECTED:
        listings, added, failures = [], [], []
        assert ia.read_email(load(name), listings, {}, added, failures, "2026-10-27") and not failures, (name, failures)
        assert listings and all(h["rent"] and h["beds"] and h["area"] for h in listings), (name, listings)
    for name in ("newsletter_zoopla", "newsletter_onthemarket"):
        listings, added, failures = [], [], []
        assert ia.read_email(load(name), listings, {}, added, failures, "2026-10-27"), name
        assert not listings and not failures, (name, listings, failures)
    # A price cut for an advert we already have moves that home's price (Gaskarth Road went to £4,999).
    home = {"id": "zoopla-74524542", "title": "Gaskarth Road", "rent": 5200, "beds": 4, "status": "new", "notes": [],
            "prices": [["2026-10-20", 5200, "zoopla"], ["2026-10-21", 5300, "rightmove"]]}
    added = []
    assert ia.read_email(load("zoopla_price_reduced"), [home], {("zoopla", "74524542"): home}, added, [], "2026-10-27")
    assert home["rent"] == 4999 and home["prices"][-1][1:] == [4999, "zoopla"] and "£5,200 to £4,999" in home["notes"][-1], home
    assert added[0].startswith("zoopla-74524542 price now") and len(added) == 5, added
    # Not again when the same email is seen twice, nor for a let home or a misread card far off the last price.
    assert not ia.new_price(home, 4999, 4, "2026-10-27", "zoopla")
    assert not ia.new_price(dict(home, status="gone"), 4800, 4, "2026-10-28", "zoopla")
    assert not ia.new_price(home, 1200, 4, "2026-10-28", "zoopla")
    # An alert with nothing readable is reported, and still marked read so it's reported once.
    blank = email.message_from_string("From: Rightmove <property@alert.rightmove.co.uk>\nSubject: 2 new homes\n\nnothing")
    failures = []
    assert ia.read_email(blank, [], {}, [], failures, "2026-10-27") and failures
    # A tracking link that can't be followed (403/429) leaves the email unread so it's retried.
    tracked = email.message_from_string("From: Sam <sam@example.com>\nSubject: look\n\nhttps://clicks.rightmove.co.uk/f/a/xyz")
    assert not ia.read_email(tracked, [], {}, [], [], "2026-10-27")
    ia.resolve = lambda url: "https://www.rightmove.co.uk/properties/94757757#/?channel=RES_LET"
    assert ("rightmove", "94757757") in ia.find_listings("https://clicks.rightmove.co.uk/f/a/xyz")
    # A forwarded link with no price or beds near it isn't a new home.
    fwd = email.message_from_string("From: Sam <sam@example.com>\nSubject: this one?\n\nhttps://www.zoopla.co.uk/to-rent/details/70000001/")
    listings = []
    assert ia.read_email(fwd, listings, {}, [], [], "2026-10-27") and not listings
    # OpenRent's plain-text part, read on its own.
    plain = next(p for p in load("openrent_hammersmith").walk() if p.get_content_type() == "text/plain")
    text = plain.get_payload(decode=True).decode(plain.get_content_charset() or "utf-8")
    found = ia.find_listings(text)
    assert ia.details_near(text, found[("openrent", "3088555")], None) == (4800, 5, "Claybrook Road, W6")


def main():
    msg = email.message_from_string(SAMPLE)
    raw, _ = ia.body_text(msg)
    found = ia.find_listings(raw)
    assert ("rightmove", "171234567") in found, found
    assert ("rightmove", "171234999") in found, found
    assert ("zoopla", "74512345") in found, found
    pos = sorted(found.values())
    rent, beds, title = ia.details_near(raw, found[("rightmove", "171234567")], pos[1])
    assert (rent, beds) == (4200, 4), (rent, beds, title)
    assert "Elsenham" in title, title
    rent, beds, title = ia.details_near(raw, found[("rightmove", "171234999")], pos[2], pos[0])
    assert (rent, beds) == (2100, 2) and "Tiny" in title, (rent, beds, title)
    rent, beds, _ = ia.details_near(raw, found[("zoopla", "74512345")], None, pos[1])
    assert rent == round(950 * 52 / 12) and beds == 4, (rent, beds)
    raw = "https://www.rightmove.co.uk/properties/94388301 Mascotte Road, London, SW15 £3,748 pcm 4 bedroom"
    rent, beds, title = ia.details_near(raw, 0, None)
    assert title.startswith("Mascotte Road") and (rent, beds) == (3748, 4), (rent, beds, title)
    existing = [{"id": "onthemarket-1", "title": "Mascotte Road, London, SW15", "rent": 3748}]
    assert ia.same_home(existing, "Mascotte Road, Putney SW15", 3750) is existing[0]
    assert ia.same_home(existing, "Mascotte Road, Putney SW15", 4200) is None
    assert ia.same_home(existing, "London SW15", 3748) is None
    cut = [{"id": "rightmove-1", "title": "Carlton Drive, \nPutney Hill, SW15", "rent": 4000, "beds": 4, "baths": 2, "links": ["https://www.rightmove.co.uk/y"]}]
    assert ia.same_home(cut, "Carlton Drive, Putney Hill SW15", 3850, 4, 2, ["https://www.zoopla.co.uk/x"]) is cut[0]
    assert ia.same_home(cut, "Carlton Drive, Putney Hill SW15", 3850, 4, 3, ["https://www.zoopla.co.uk/x"]) is None
    assert ia.same_home(cut, "Carlton Drive, Putney Hill SW15", 3850) is None
    for t, want in [("Firstway, London, SW20", "firstway"), ("8 Bucharest Road Battersea, SW18", "bucharest road"),
                    ("Raynes Park, London", ""), ("Farnham Gardens – London Property Guru advert", "farnham gardens"),
                    ("Chasefield Rd, London SW17", "chasefield road"), ("St. Ann's Park Road", "st. ann's park road"),
                    ("5 Bed Terraced House, Claybrook Road, W6", "claybrook road"), ("Fairway London SW20", "fairway"),
                    ("chpk0457673, Cornford Grove, Balham, SW12", "cornford grove")]:
        assert ia.street(t) == want, (t, ia.street(t))
    for t, want in [("Availability date: 24 Oct 2026", "2026-10-24"), ("24/10/2026", "2026-10-24"),
                    ("24 October 2026", "2026-10-24"), ("Available now", None)]:
        assert ia.avail_date(t) == want, (t, ia.avail_date(t))
    fairway = [{"title": "Fairway, London SW20", "rent": 3750, "beds": 5, "baths": 2, "available": "24/10/2026"}]
    assert ia.same_home(fairway, "Raynes Park, London", 3750, 5, 2, (), "Availability date: 24 Oct 2026") is fairway[0]
    assert ia.same_home(fairway, "Raynes Park, London", 3750, 5, 2, (), "1 Nov 2026") is None
    # Several similar homes on one street: a second advert on a portal the home is already on is another home.
    rm = [{"id": "rightmove-1", "title": "Firstway, London SW20", "rent": 4000, "beds": 4, "baths": 2, "links": ["https://www.rightmove.co.uk/properties/1"]}]
    assert ia.same_home(rm, "Firstway, SW20", 4000, 4, 2, ["https://www.rightmove.co.uk/properties/2"]) is None
    assert ia.same_home(rm, "Firstway, SW20", 4000, 4, 2, ["https://www.zoopla.co.uk/to-rent/details/2/", "https://www.rightmove.co.uk/properties/2"]) is None
    assert ia.same_home(rm, "Firstway, SW20", 3980, 4, 2, ["https://www.zoopla.co.uk/to-rent/details/2/"]) is rm[0]
    bucharest = [{"title": "Bucharest Road, Battersea", "rent": 4995, "beds": 5, "baths": 2, "links": ["https://www.dexters.co.uk/x"]}]
    assert ia.same_home(bucharest, "Bucharest Road, London, SW18", 5000, 5, 3, ["https://www.onthemarket.com/details/3/"]) is None
    # The 8% price-cut rule is for portals lagging each other, not an agent's own site against a portal.
    jacksons = [{"title": "Squarey Street", "rent": 4250, "beds": 4, "baths": 2, "links": ["https://www.jacksonsestateagents.com/properties/1/lettings"]}]
    assert ia.same_home(jacksons, "Squarey Street, Earlsfield", 4500, 4, 2, ["https://www.zoopla.co.uk/to-rent/details/4/"]) is None
    sweep_links()
    ia.merge_price(cut[0], 3850, "test")
    assert cut[0]["rent"] == 3850 and "£4,000 vs £3,850" in cut[0]["notes"][0], cut[0]
    for t, want in [("£4,999 pcm (£1,153.62 pw) Reduced by £138.69 pw", 4999), ("Reduced by £138.69 pw £4,500 pcm", 4500),
                    ("£12,500 pcm", 12500), ("£1,084.62", 4700), ("£950 pw", 4117)]:
        assert ia.details_near("https://www.zoopla.co.uk/to-rent/details/1/ " + t, 0, None)[0] == want, (t, ia.details_near(t, 0, None))
    assert ia.area_from("Wendell Road, London W12") == "W12" and ia.area_from("Overstone Road, W6") == "W6"
    fixtures()
    import check_live as cl
    pad = " " * 6000  # real advert pages; short bodies count as blocked
    otm = "https://www.onthemarket.com/details/8848009/"
    assert cl.verdict(otm, 200, otm, pad + '{"labelText":"Let agreed"}') == "let"
    assert cl.verdict(otm, 200, otm, pad + '{"labelText":"Reduced"}') == "live"
    rm = "https://www.rightmove.co.uk/properties/90369216"
    assert cl.verdict(rm, 200, rm, pad + '<span class="ksc_lozenge">LET AGREED</span>') == "let"
    assert cl.verdict(rm, 200, rm, pad + 'href="?includeLetAgreed=true"') == "live"
    assert cl.verdict(rm, 410, rm, "") == "removed"
    zp = "https://www.zoopla.co.uk/to-rent/details/74268053/"
    assert cl.verdict(zp, 200, "https://www.zoopla.co.uk/to-rent/property/london/longmead-road/", pad) == "removed"
    assert cl.verdict(zp, 200, zp, pad + '\\"listingStatus\\":\\"to_rent\\"') == "live"
    assert cl.verdict("https://www.jacksonsestateagents.com/properties/1/lettings", 403, "", "") is None
    assert cl.verdict(otm, 200, otm, "<title>Just a moment...</title>" + pad) is None
    assert cl.verdict(otm, 200, otm, '{"labelText":"Let agreed"}') is None  # too short to be the advert
    # A withdrawn OnTheMarket advert stays up with status "retracted"
    assert cl.verdict(otm, 200, otm, pad + '"property-id":8848009,"http-status":"200","status":"retracted"') == "removed"
    assert cl.verdict(otm, 200, otm, pad + '"property-id":8848009,"http-status":"200","status":"live"') == "live"
    fx = "https://www.foxtons.co.uk/properties-to-rent/sw12/chpk3403623"
    assert cl.verdict(fx, 200, "https://www.foxtons.co.uk/properties-to-rent/sw12#gone", pad) == "removed"
    assert cl.verdict(fx, 200, "https://www.foxtons.co.uk/properties-to-rent/sw12", pad) is None  # slow, not gone
    assert cl.photo(otm, '<meta property="og:image" content="https://media.onthemarket.com/properties/8848009/1/image-0-480x320.jpg"/>') == "https://media.onthemarket.com/properties/8848009/1/image-0-480x320.jpg"
    # Rightmove: .png photos too, and only the advert's own (property id in the path = id in the URL)
    import re
    rm_id = re.search(r"/properties/(\d+)", rm).group(1)
    assert cl.photo(rm, f'"https://media.rightmove.co.uk/dir/property-photo/ab/{rm_id}/cd_max_135x100.png"').endswith(f"/{rm_id}/cd_max_476x317.png")
    assert cl.photo(rm, f'x "https://media.rightmove.co.uk/dir/property-photo/1a/{rm_id}/3_max_135x100.jpeg" y').endswith("3_max_476x317.jpeg")
    assert cl.photo(rm, '"https://media.rightmove.co.uk/dir/property-photo/ab/11111111/cd_max_135x100.jpeg"') is None
    # a removed OnTheMarket advert's page shows another advert's og:image
    assert cl.photo("https://www.onthemarket.com/details/5/", '<meta property="og:image" content="https://media.onthemarket.com/properties/7/88/image-0-480x320.jpg"/>') is None
    assert cl.photo("https://www.onthemarket.com/details/5/", '<meta property="og:image" content="https://media.onthemarket.com/properties/5/88/image-0-480x320.jpg"/>').startswith("https://")
    assert cl.photo(otm, '<meta property="og:image" content="http://staticcdn.openrent.co.uk/images/logos/share-graphic-2.jpg"/>') is None
    # the home's map pin from its advert page (real page fragments, 10 Nov)
    assert cl.coords(rm, r'\"showMap\":6},51.463152,-0.165146,0,15,\"ACCURATE_POINT\",{') == [51.463152, -0.165146]
    assert cl.coords(otm, '"location":{"lon":-0.147391,"lat":51.451409},"websiteRedirectUrl":"x","location":{"lon":-0.145081,'
                          '"lat":51.446929},"breadcrumbs":[') == [51.446929, -0.145081]  # the first one is the agent's office
    assert cl.coords("https://www.zoopla.co.uk/to-rent/details/1/", "webp?marker=-0.145081%2C51.446929%7Cmap") == [51.446929, -0.145081]
    assert cl.coords("https://www.openrent.co.uk/3088683", 'data-lat="51.44339"\r\n   data-lng="-0.1345781"') == [51.44339, -0.1345781]
    assert cl.coords(fx, '"geo":{"@type":"GeoCoordinates","latitude":51.488044,"longitude":-0.253742}') == [51.488044, -0.253742]
    assert cl.coords(rm, "nothing here") is None
    # photo matching: the same photo resized matches, a different one doesn't
    import photo_dupes as pd
    assert pd.judge(["0f0f0f0f0f0f0f0f", "ffff0000ffff0000", "1234567812345678"], ["0f0f0f0f0f0f0f0e", "ffff0000ffff0001", "1234567812345679"]) == "same"
    assert pd.judge(["0000000000000000", "ffffffffffffffff", "00000000ffffffff", "ffffffff00000000"],
                    ["0f0f0f0f0f0f0f0f", "f0f0f0f0f0f0f0f0", "00ff00ff00ff00ff", "ff00ff00ff00ff00"]) == "different"
    assert pd.judge(["0000000000000000"], ["0f0f0f0f0f0f0f0f"]) is None  # too few photos to say
    # only the advert's own photos (not the "similar homes" strip), whether .jpeg or .png
    got = pd.gallery(rm, '"https://media.rightmove.co.uk/dir/property-photo/ab1/90369216/cd2_max_135x100.jpeg" '
                         '"https://media.rightmove.co.uk/property-photo/ab1/90369216/cd2.jpeg" '
                         '"https://media.rightmove.co.uk/property-photo/ef3/90369216/ef3.png" '
                         '"https://media.rightmove.co.uk/property-photo/zz9/11111111/zz9.jpeg"')
    assert got == ["https://media.rightmove.co.uk/dir/property-photo/ab1/90369216/cd2_max_476x317.jpeg",
                   "https://media.rightmove.co.uk/dir/property-photo/ef3/90369216/ef3_max_476x317.png"], got
    otm_page = ('"https://media.onthemarket.com/properties/5/99/image-0-1024x1024.png" '
                '"https://media.onthemarket.com/properties/7/88/image-0-480x320.jpg"')
    assert pd.gallery("https://www.onthemarket.com/details/5/", otm_page) == ["https://media.onthemarket.com/properties/5/99/image-0-480x320.webp"]
    # a removed advert's page shows other homes: none of them are its photos, og:image included
    assert pd.gallery("https://www.onthemarket.com/details/6/", otm_page + '<meta property="og:image" content="https://x/y.jpg">') == []
    # each listing's photo from its email card (Zoopla's checked against the real adverts, 10 Nov)
    for name, portal, pid, want in [("zoopla_new", "zoopla", "74612934", "f77d7c2bc0e281276849441b59b418956bd5a79d.jpg"),
                                    ("zoopla_new", "zoopla", "72461747", "d147eb46e72a9420c802e55f23842357bf590c84.jpg"),
                                    ("rightmove", "rightmove", "94760382", "/94760382/a9ee54adc8cbbbb02319e195c3826ca9_max_296x197.jpeg"),
                                    ("onthemarket_new", "onthemarket", "19039243", "/19039243/1654630650/image-0-480x320.jpg"),
                                    ("openrent_hammersmith", "openrent", "3088555", None)]:  # its picture is another listing's
        raw, _ = ia.body_text(load(name))
        found = ia.find_listings(raw)
        at = found[(portal, pid)]
        nxt = min((p for p in found.values() if p > at), default=None)
        got = ia.photo_near(raw, portal, pid, at, nxt)
        assert (got is None and want is None) or (got and want and got.endswith(want)), (name, pid, got)
        assert got is None or got.startswith("https://"), (name, pid, got)  # emails carry http:// photos; stored as https
    assert pd.common(["0f0f0f0f0f0f0f0f"], ["0f0f0f0f0f0f0f00"], pd.SINGLE_BITS) == 1
    assert pd.common(["0f0f0f0f0f0f0f0f"], ["0f0f0f0f0f0f00ff"], pd.SINGLE_BITS) == 0  # 8 bits: too far for one photo
    # parser edge cases
    for t, want in [("From £4,000 pcm 4 bed", (4000, 4)), ("Holding deposit: £923. £4,000 pcm", (4000, None)),
                    ("£4,333.33 4-bedroom", (4333, 4)), ("Four bedroom house £4,100 pcm", (4100, 4)),
                    ("10 Bedford Road £4,000 pcm", (4000, None))]:
        got = ia.details_near("https://www.zoopla.co.uk/to-rent/details/1/ " + t, 0, None)[:2]
        assert got == want, (t, got)
    assert ia.EXCLUDED_AREAS.search("Teddington TW11") and not ia.EXCLUDED_AREAS.search("Chiswick W4")
    # an emailed cut on a site with no earlier price there is compared with the current rent
    home = {"rent": 5200, "beds": 4, "status": "new", "prices": [["2026-10-20", 5200, "rightmove"]], "notes": []}
    assert ia.new_price(home, 4999, 4, "2026-10-30", "zoopla") and home["rent"] == 4999, home
    # a relist on the same portal joins the home once one of its adverts is down
    relist = [{"id": "a", "title": "Ivy Crescent, W4", "rent": 4150, "beds": 4, "status": "new",
               "links": ["https://www.zoopla.co.uk/to-rent/details/1/"]}]
    zp2 = ["https://www.zoopla.co.uk/to-rent/details/2/"]
    assert ia.same_home(relist, "Ivy Crescent, Chiswick W4", 4147, 4, None, zp2) is None
    relist[0]["off_market"] = {"why": "Advert taken down on Zoopla, still live on Marsh & Parsons"}
    assert ia.same_home(relist, "Ivy Crescent, Chiswick W4", 4147, 4, None, zp2) is relist[0]
    import agent_feeds
    assert agent_feeds.monthly(1154) == 5000 and agent_feeds.monthly(1038) == 4500
    # ... or once check_live has listed one of its adverts as down while another is live
    relist[0].pop("off_market")
    relist[0]["down"] = ["https://www.zoopla.co.uk/to-rent/details/1/"]
    assert ia.same_home(relist, "Ivy Crescent, Chiswick W4", 4147, 4, None, zp2) is relist[0]
    # excluded postcodes are found in a link's path too, not in its query
    assert ia.excluded("Mitcham Lane", "https://www.openrent.co.uk/property-to-rent/london/4-bed-maisonette-mitcham-lane-sw16/3037368")
    assert not ia.excluded("Chiswick W4", "https://www.openrent.co.uk/3037368?src=sw16")
    # Hamptons gives a relist a new property number but keeps its P-reference
    import merge_sweep
    assert (merge_sweep.keys(["https://www.hamptons.co.uk/properties/22149582/lettings/P328691"])
            == merge_sweep.keys(["https://www.hamptons.co.uk/properties/22254628/lettings/P328691"]))
    # a sweep's "previous rent" £1-5 off the current one is conversion jitter, not a cut
    h = {"prices": [["2026-11-01", 3300, "rightmove"]]}
    merge_sweep.portal_history(h, {"previous_rent_gbp": "3302"}, 3300, "rightmove")
    assert h["prices"] == [["2026-11-01", 3300, "rightmove"]], h
    merge_sweep.portal_history(h, {"previous_rent_gbp": "3500"}, 3300, "rightmove")
    assert h["prices"][0] == ["", 3500, "rightmove"], h
    # the shown rent leaves out sites whose adverts are all down
    h = {"rent": 3350, "links": ["https://www.rightmove.co.uk/properties/1", "https://www.zoopla.co.uk/to-rent/details/2/"],
         "down": ["https://www.zoopla.co.uk/to-rent/details/2/"],
         "prices": [["2026-09-25", 3350, "zoopla"], ["2026-11-03", 3850, "rightmove"]]}
    assert ia.shown_rent(h) == 3850
    # rents within £4 are a weekly price converted back slightly off: no rent change, no "was £X" entry
    h = {"rent": 3300, "beds": 4, "status": "new", "notes": [], "prices": [["2026-10-18", 3300, "rightmove"]]}
    ia.record_price(h, 3301, "2026-10-31", "rightmove")
    assert h["prices"] == [["2026-10-18", 3300, "rightmove"]], h
    assert not ia.new_price(h, 3302, 4, "2026-10-31", "rightmove") and h["rent"] == 3300 and not h["notes"], h
    assert not ia.new_price(h, 3298, 4, "2026-10-31", "zoopla") and len(h["prices"]) == 1, h
    ia.record_price(h, 3200, "2026-11-01", "rightmove")  # a real cut is still recorded
    assert h["prices"][-1] == ["2026-11-01", 3200, "rightmove"], h
    h = {"rent": 4950, "prices": [["2026-10-28", 4950, "rightmove"], ["2026-10-28", 4949, "marshandparsons"]]}
    assert ia.shown_rent(h) == 4950  # another site £1 lower doesn't move the rent
    h["prices"].append(["2026-11-01", 4800, "rightmove"])
    assert ia.shown_rent(h) == 4800
    # Nothing south of Earlsfield bar Tooting and Balham; Earls Court is in
    from search_area import inside, south_out
    from stations import rule_out_south
    for where, out in [((51.4424, -0.1876), False), ((51.4339, -0.1816), False), ((51.4275, -0.1680), False),
                       ((51.4200, -0.1680), False), ((51.4431, -0.1525), False), ((51.4454, -0.2066), False),
                       ((51.4214, -0.2064), True), ((51.4343, -0.1991), True), ((51.4180, -0.1780), True),
                       ((51.4268, -0.1790), False), ((51.4290, -0.1835), False), ((51.4250, -0.1420), False),  # all of Tooting: St George's, Summerstown, Furzedown
                       ((51.4254, -0.1887), True),  # Haydons Road
                       ((51.4092, -0.2302), True)]:
        assert south_out(where) == out, where
        assert out or inside(*where), where
    assert inside(51.4920, -0.1934) and not inside(51.4945, -0.1829)  # Earls Court in, Gloucester Road out
    assert inside(51.4459, -0.1341) and inside(51.4445, -0.1320)  # Copthorne Avenue and Lexton Gardens, SW12
    assert not ia.excluded("Lexton Gardens, Streatham Hill, London SW12") and ia.excluded("Streatham Hill, London SW2")
    homes = [{"status": "new", "loc": [51.4214, -0.2064]}, {"status": "shortlist", "loc": [51.4214, -0.2064]},
             {"status": "new", "loc": [51.4275, -0.1680]}]
    assert rule_out_south(homes) == 1 and homes[0]["status"] == "no" and homes[1]["status"] == "shortlist"
    assert homes[2]["status"] == "new" and rule_out_south(homes) == 0
    test_check_live()
    print("ok")


def test_check_live():
    """check_live.main on a fake list: down adverts, relists, let warnings, gone homes and rents from live adverts."""
    import contextlib
    import io
    import json
    import tempfile
    import check_live as cl
    rm = "https://www.rightmove.co.uk/properties/{}"
    otm = "https://www.onthemarket.com/details/{}/"
    pad = "x" * 6000
    page = {  # url -> (code, html)
        rm.format(1): (410, ""), rm.format(2): (200, pad + "content='4 bedroom house for rent in A Road, SW18 for £3,850 pcm. Marketed by X'"
                                    "<dt>Furnish type: </dt><dd>Part furnished</dd>"),
        otm.format(3): (200, pad + '"http-status":"200","status":"live" "priceRaw":3800,'
                                   '"lettingDetails":{"items":["Available now","Furnished","Deposit: £4326.00"]}'),
        rm.format(4): (200, pad + '<span>LET AGREED</span>'), rm.format(5): (200, pad + "content='4 bedroom house for rent in B Road for £4,000 pcm'"),
        rm.format(6): (200, pad + '<span>LET AGREED</span>'), otm.format(7): (200, pad + '"http-status":"200","status":"live" "priceRaw":4000,'),
        rm.format(8): (410, ""),
        rm.format(9): (200, pad + "content='4 bedroom house for rent in E Road for £3,301 pcm'"),
        otm.format(10): (200, pad + '"http-status":"200","status":"live" "priceRaw":4949,'),
        rm.format(11): (200, pad + '<span>LET AGREED</span>'),
        rm.format(12): (410, ""), rm.format(14): (410, ""),
        "https://www.zoopla.co.uk/to-rent/details/13/": (403, ""), "https://www.zoopla.co.uk/to-rent/details/15/": (403, ""),
        rm.format(16): (410, ""), "https://www.zoopla.co.uk/to-rent/details/17/": (403, ""),
    }
    homes = [
        {"id": "relisted", "title": "A Road", "rent": 3350, "beds": 4, "status": "new", "links": [rm.format(1), rm.format(2), otm.format(3)],
         "prices": [["2026-09-25", 3350, "rightmove"]]},
        {"id": "rm-relist", "title": "B Road", "rent": 4000, "beds": 4, "status": "new", "links": [rm.format(4), rm.format(5)]},
        {"id": "slow-agent", "title": "C Road", "rent": 4000, "beds": 4, "status": "new", "links": [rm.format(6), otm.format(7)]},
        {"id": "gone", "title": "D Road", "rent": 4000, "beds": 4, "status": "new", "links": [rm.format(8)]},
        # weekly prices converted back £1 off: the rent and the price history stay as they were
        {"id": "jitter", "title": "E Road", "rent": 3300, "beds": 4, "status": "new", "links": [rm.format(9)],
         "prices": [["2026-10-18", 3300, "rightmove"]], "notes": []},
        {"id": "jitter-new-site", "title": "F Road", "rent": 4950, "beds": 4, "status": "new", "links": [otm.format(10)],
         "prices": [["2026-10-28", 4950, "rightmove"]], "notes": []},
        # already ruled out (excluded area): it goes let, but isn't "newly off the market"
        {"id": "ruled-out", "title": "G Road", "rent": 4000, "beds": 4, "status": "no", "ruled_out": "excluded area",
         "links": [rm.format(11)]},
        # taken down on Rightmove, Zoopla unreadable: held as "not checked yet", not gone
        {"id": "held", "title": "H Road", "rent": 4000, "beds": 4, "status": "new",
         "links": [rm.format(12), "https://www.zoopla.co.uk/to-rent/details/13/"]},
        # held for HOLD_DAYS already with no sweep saying live: now gone
        {"id": "held-long", "title": "I Road", "rent": 4000, "beds": 4, "status": "new", "unconfirmed": "2020-01-01",
         "links": [rm.format(14), "https://www.zoopla.co.uk/to-rent/details/15/"]},
        # the same, but last night's sweep opened the Zoopla advert and found it live: no warning, just rechecked
        {"id": "vouched", "title": "J Road", "rent": 4000, "beds": 4, "status": "new", "sweep_live": cl.datetime.date.today().isoformat(),
         "links": [rm.format(16), "https://www.zoopla.co.uk/to-rent/details/17/"]},
    ]
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "l.json"
        json.dump(homes, open(f, "w", encoding="utf-8"))
        real = cl.fetch, cl.time.sleep, sys.argv
        cl.fetch = lambda u: (page[u][0], u, page[u][1])
        cl.time.sleep = lambda s: None
        sys.argv = ["check_live.py", "--file", str(f)]
        log = io.StringIO()
        try:
            with contextlib.redirect_stdout(log):
                cl.main()
        finally:
            cl.fetch, cl.time.sleep, sys.argv = real
        out = {h["id"]: h for h in json.load(open(f, encoding="utf-8"))}
    summary = next(x for x in log.getvalue().splitlines() if " homes checked: " in x)
    assert summary.startswith("10 homes checked: 2 newly off the market,"), summary  # "gone", "held-long"; not "ruled-out"
    assert "1 newly held" in summary and "Zoopla 3" in log.getvalue(), log.getvalue()
    v = out["vouched"]
    assert v["status"] == "new" and "off_market" not in v and "unconfirmed" not in v and "Zoopla" in v["recheck"], v
    assert out["relisted"]["furnished"] == "furnished", out["relisted"]  # Rightmove says part, OnTheMarket furnished
    assert "furnished" not in out["gone"]
    for words, want in (("Furnished or unfurnished, landlord is flexible", "either"), ("part_furnished", "part"), ("Ask agent", None),
                        ("At tenant choice", "either"), ("Unfurnished", "unfurnished"), ("Fully Furnished", "furnished"),
                        ("Part furnished or unfurnished", "part"), ("furnished_or_unfurnished", "either"), ("", None), (None, None)):
        assert cl.furnish_word(words) == want, (words, cl.furnish_word(words))
    assert cl.furnishing("https://www.zoopla.co.uk/to-rent/details/1/", 'x\\"furnishedState\\":\\"unfurnished\\"') == "unfurnished"
    assert cl.furnishing("https://www.openrent.co.uk/1234567", "<td>Furnishing</td>  <td>Furnished</td>") == "furnished"
    # the portal's field is empty or "Ask agent": the advert's own tags, bullets and description still count
    ask = "Furnish type: </dt><dd>Ask agent</dd>"
    # move-in date off the advert: a date, "now" (said so, or the date has passed) or None
    assert cl.available(rm.format(1), "Let available date: </dt><dd>26/01/2099</dd>") == "2099-01-26"
    assert cl.available(rm.format(1), "Let available date: </dt><dd>Now</dd>") == "now"
    assert cl.available(rm.format(1), "Let available date: </dt><dd>01/10/2026</dd>") == "now"
    assert cl.available(rm.format(1), "Let available date: </dt><dd>Ask agent</dd>") is None
    assert cl.available("https://www.onthemarket.com/details/1/", '"items":["Availability date: 1 Feb 2099","Part furnished"]') == "2099-02-01"
    assert cl.available("https://www.zoopla.co.uk/to-rent/details/1/", '<div class="x">Available from 1 February 2099</div>') == "2099-02-01"
    assert cl.available("https://www.zoopla.co.uk/to-rent/details/1/", '"label":"Available immediately"') == "now"
    assert cl.available("https://www.openrent.co.uk/1", '<td class="fw-medium">Available From</td> <td class="text-nowrap">27 January, 2099</td>') == "2099-01-27"
    assert cl.move_in(["2099-02-01", "2099-01-27", "2099-02-01", None]) == "2099-02-01"  # most adverts agree
    assert cl.move_in(["2099-02-01", "2099-01-27"]) == "2099-01-27"                      # a tie: the earliest
    assert cl.move_in(["now", "2099-01-27"]) == "Now" and cl.move_in([None]) is None
    assert cl.furnishing(rm.format(1), ask) is None
    assert cl.furnishing(rm.format(1), ask + "<div>two bathrooms and private garden. Property comes furnished.</div>") == "furnished"
    assert cl.furnishing(rm.format(1), ask + "<div>Offered part-furnished, available now</div>") == "part"
    assert cl.furnishing("https://www.zoopla.co.uk/to-rent/details/1/", '"furnished_state":""<span>Furnished/unfurnished ~ available 10th</span>') == "either"
    assert cl.furnishing("https://www.zoopla.co.uk/to-rent/details/1/", '<span class="attributeText">Furnished</span>') == "furnished"
    assert cl.furnishing("https://www.onthemarket.com/details/1/", '"furnished":null Available Now<br/>Unfurnished<br/>Holding Deposit') == "unfurnished"
    assert cl.furnishing(rm.format(1), ask + '"UFURNISH_SHOPPABLE" <a>Furnished lettings in London</a> beautifully furnished throughout') is None
    assert cl.furnishing("https://www.foxtons.co.uk/properties-to-rent/w12/chpk1", '"furnished":"Semi","priceFrom"') == "part"
    assert cl.furnished(["furnished", None, "unfurnished"]) == "either" and cl.furnished([None]) is None
    assert ia.excluded("Portland Road, Tottenham, Haringey, London, N15") and ia.excluded("Grove Park Road, London N15")
    assert not ia.excluded("Lime Grove, London, W12 8EE") and not ia.excluded("Elsenham Street, Southfields, London SW18")
    h = out["held"]
    assert h["status"] == "new" and h["off_market"]["unconfirmed"] and h["unconfirmed"], h
    assert h["off_market"]["why"] == "Taken down on Rightmove; Zoopla advert not checked yet", h
    assert out["held-long"]["status"] == "gone" and out["held-long"]["off_market"]["why"] == "Advert taken down on Rightmove"  # "gone" only, not "ruled-out"
    assert out["ruled-out"]["status"] == "no" and out["ruled-out"]["off_market"]["why"] == "Let agreed on Rightmove"
    j = out["jitter"]
    assert j["rent"] == 3300 and j["prices"] == [["2026-10-18", 3300, "rightmove"]] and not j["notes"], j
    j = out["jitter-new-site"]
    assert j["rent"] == 4950 and j["prices"] == [["2026-10-28", 4950, "rightmove"]] and not j["notes"], j
    assert " 1 rents changed" in summary, summary  # only "relisted"; the jitter homes don't count
    a = out["relisted"]
    assert a["status"] == "new" and "off_market" not in a and a["down"] == [rm.format(1)], a
    assert a["rent"] == 3800, a  # lowest of what the live adverts ask, not the stale £3,350
    b = out["rm-relist"]  # let on an old Rightmove advert, live on its Rightmove relist: no warning
    assert b["status"] == "new" and "off_market" not in b and b["down"] == [rm.format(4)], b
    c = out["slow-agent"]
    assert c["status"] == "new" and c["off_market"]["why"] == "Let agreed on Rightmove, still live on OnTheMarket", c
    assert out["gone"]["status"] == "gone" and out["gone"]["off_market"]["why"] == "Advert taken down on Rightmove"
    test_photo_dupes()
    test_agent_feeds()
    test_floor_size()


def test_agent_feeds():
    """agent_feeds.feed on a fake list, then check_live.main: an agent's own word that a home is taken settles it."""
    import contextlib
    import io
    import json
    import tempfile
    import agent_feeds as af
    import check_live as cl
    rm = "https://www.rightmove.co.uk/properties/{}"
    wk = "https://www.winkworth.co.uk/properties/to-let/{}-london-sw17/{}"
    putney, tooting = [51.4610, -0.2160], [51.4270, -0.1680]  # both inside the drawn area
    assert af.inside(*putney) and af.inside(*tooting)
    homes = [
        {"id": "twin", "title": "Noyna Road, Tooting, SW17", "rent": 4300, "beds": 4, "baths": 2, "status": "new", "loc": tooting, "links": [rm.format(1)]},
        {"id": "relist", "title": "Glasford Street, SW17", "rent": 4350, "beds": 4, "status": "new", "loc": tooting,
         "links": [rm.format(2), wk.format("glasford-street", "TOO250001")]},
        {"id": "long-road", "title": "Garratt Lane, SW18", "rent": 4000, "beds": 4, "baths": 2, "status": "new", "loc": putney, "links": [rm.format(3)]},
        {"id": "match", "title": "Valnay Street, Tooting, SW17", "rent": 4200, "beds": 5, "baths": 3, "status": "new", "loc": tooting, "links": [rm.format(4)]},
    ]

    def row(ref, title, rent, state, at=tooting, beds=4, baths=2, site="winkworth"):
        return {"site": site, "id": ref, "url": wk.format(title.split(",")[0].lower().replace(" ", "-"), ref), "title": title, "rent": rent, "beds": beds,
                "baths": baths, "lat": at[0], "lng": at[1], "state": state, "label": "Let Agreed" if state == "taken" else "Available", "photo": None}
    rows = [
        row("TOO260608", "Noyna Road, London, SW17", 4300, "taken"),            # the listed home's own agent says let
        row("TOO250001", "Glasford Street, London, SW17", 4350, "taken"),       # an old advert of a relist...
        row("TOO260700", "Glasford Street, London, SW17", 4350, "live"),        # ...that the same agent has live again
        row("TOO260701", "Garratt Lane, London, SW17", 4000, "live"),           # same road name, 4 km away: another home
        row("TOO260702", "Valnay Street, London, SW17", 4200, "live", beds=5, baths=3),  # the same home: linked
        row("TOO260703", "Mellison Road, London, SW17", 3900, "taken"),         # taken and never listed: nothing to do
        row("TOO260704", "Franciscan Road, London, SW17", 3900, "live"),        # live and never listed: a new home
        row("TOO260705", "Sir Alexander Road, London, W3", 3300, "live"),       # an excluded postcode
        row("TOO260706", "Far Road, London, SE9", 3900, "live", at=[51.45, 0.05]),  # outside the area
        row("TOO260707", "Dear Road, London, SW17", 5600, "live"),              # over our rent
    ]
    status, added, taken = {"_read": {"winkworth": "2026-12-19"}}, [], []
    af.feed(homes, rows, status, "2026-12-19", added, taken)
    by = {h["id"]: h for h in homes}
    assert len(homes) == 6 and {"winkworth-too260701", "winkworth-too260704"} <= set(by), [h["id"] for h in homes]
    assert by["twin"]["links"][-1].endswith("TOO260608") and taken == ["twin"], (by["twin"], taken)
    assert by["relist"]["links"][-1].endswith("TOO260700") and len(by["long-road"]["links"]) == 1
    assert by["match"]["links"][-1].endswith("TOO260702") and by["winkworth-too260704"]["loc"] == tooting
    assert status["winkworth:too260608"] == ["taken", "Let Agreed", "2026-12-19"] and status["winkworth:too260700"][0] == "live", status
    assert status["winkworth:too260703"] == ["taken", "Let Agreed", "2026-12-19"] and len(added) == 5, (status, added)  # remembered
    # ...so a home listed later on that street isn't taken off by this old let
    later = homes + [{"id": "later", "title": "Mellison Road, SW17", "rent": 3900, "beds": 4, "status": "new", "loc": tooting, "added": "2026-12-25", "links": [rm.format(9)]}]
    af.feed(later, rows, status, "2026-12-26", [], [])
    assert later[-1]["links"] == [rm.format(9)], later[-1]
    again, taken2 = [], []
    af.feed(homes, rows, status, "2026-12-20", again, taken2)  # a second run changes nothing
    assert not again and not taken2 and len(homes) == 6 and status["winkworth:too260608"][2] == "2026-12-19", (again, taken2)
    # a taken advert with other baths, or one two listed homes fit, is nobody's twin; an agent's unknown label is not "taken"
    assert af.taken_twin(homes, row("X1", "Noyna Road, London, SW17", 4300, "taken")) is by["twin"]
    assert af.taken_twin(homes, row("X1", "Noyna Road, London, SW17", 4300, "taken", baths=4)) is None
    assert af.taken_twin(homes, row("X1", "Noyna Road, London, SW17", 4300, "taken", baths=3)) is by["twin"]  # one out: a WC counted or not
    side = {"id": "side", "title": "Wimbledon Park Side, Southfields, London, SW19", "rent": 3250, "beds": 4, "status": "new", "loc": [51.443781, -0.222149]}
    assert not af.street(side["title"])
    assert af.pin_twin([side], row("X2", side["title"], 3250, "live", at=[51.4439, -0.22251])) is side          # 28 m away, no street to compare
    assert af.pin_twin([side], row("X2", side["title"], 3250, "live", at=[51.4450, -0.22251])) is None           # 135 m away
    assert af.pin_twin([dict(side, title="Noyna Road, SW17")], row("X2", "Other Road, SW19", 3250, "live", at=[51.4439, -0.22251])) is None
    assert af.taken_twin(homes + [dict(by["twin"], id="twin2")], row("X1", "Noyna Road, London, SW17", 4300, "taken")) is None
    for words, want in (("Under Offer", "taken"), ("Let Agreed", "taken"), ("Let", "taken"), ("To Let", "live"), ("Available", "live"),
                        ("New Instruction", "live"), ("Coming soon", "unknown"), ("", "unknown"), (None, "unknown"),
                        ("Short Let", "unknown"), ("Unavailable", "unknown"), ("  let   agreed ", "taken")):
        assert af.state(words) == want, (words, af.state(words))
    assert af.state("", "live") == "live"
    bare = [{"id": "bare", "title": "Bare Road, SW17", "rent": 4000, "beds": 4, "status": "new", "url": wk.format("bare-road", "TOO260800")}]
    af.feed(bare, [row("TOO260800", "Bare Road, London, SW17", 4000, "live")], {}, "2026-12-19", [], [])  # no links: no crash
    assert bare[0]["links"] == [bare[0]["url"]]
    # a portal home with only `url` keeps that advert when an agent's is linked to it
    solo = [{"id": "solo", "title": "Solo Road, SW17", "rent": 4000, "beds": 4, "baths": 2, "status": "new", "url": rm.format(20)}]
    af.feed(solo, [row("TOO260801", "Solo Road, London, SW17", 4000, "live")], {}, "2026-12-19", [], [])
    assert solo[0]["links"] == [rm.format(20), wk.format("solo-road", "TOO260801")], solo
    # the agent's label turning unfamiliar clears what it said before
    said = {"winkworth:too260608": ["taken", "Let Agreed", "2026-12-19"]}
    af.feed(homes, [dict(row("TOO260608", "Noyna Road, London, SW17", 4300, "unknown"), label="Short Let")], said, "2026-12-21", [], [])
    assert said == {}, said
    # two homes on one pin, or other baths: no pin twin
    assert af.pin_twin([side, dict(side, id="side2")], row("X2", side["title"], 3250, "live", at=[51.4439, -0.22251])) is None
    assert af.pin_twin([dict(side, baths=5)], row("X2", side["title"], 3250, "live", at=[51.4439, -0.22251])) is None

    pad = "x" * 6000
    live = (200, pad + "content='4 bedroom house for rent in A Road, SW17 for £4,300 pcm'")
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "l.json"
        json.dump(homes, open(f, "w", encoding="utf-8"))
        real = cl.fetch, cl.time.sleep, sys.argv, dict(cl._said)
        cl.fetch = lambda u: (live[0], u, live[1]) if "rightmove" in u else (200, u, pad)
        cl.time.sleep = lambda s: None
        sys.argv = ["check_live.py", "--file", str(f)]
        cl._said.clear()
        cl._said.update(status, _read={"winkworth": datetime.date.today().isoformat()})
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                cl.main()
            out = {h["id"]: h for h in json.load(open(f, encoding="utf-8"))}
            assert out["twin"]["status"] == "gone" and out["twin"]["off_market"]["why"] == "Let agreed on Winkworth", out["twin"]
            assert out["relist"]["status"] == "new" and "off_market" not in out["relist"], out["relist"]  # its agent has it live again
            assert out["match"]["status"] == "new" and out["winkworth-too260704"]["status"] == "new"
            # the agent's list not read for days and "taken" first seen long ago: it says nothing, the portals stand
            cl._said["_read"] = {"winkworth": "2026-01-01"}
            cl._said["winkworth:too260608"] = ["taken", "Let Agreed", "2026-01-01"]
            json.dump(homes, open(f, "w", encoding="utf-8"))
            with contextlib.redirect_stdout(io.StringIO()):
                cl.main()
            out = {h["id"]: h for h in json.load(open(f, encoding="utf-8"))}
            assert out["twin"]["status"] == "new" and "off_market" not in out["twin"], out["twin"]
        finally:
            cl.fetch, cl.time.sleep, sys.argv = real[:3]
            cl._said.clear()
            cl._said.update(real[3])
    assert cl.advert_key("https://www.kfh.co.uk/property-to-rent/4-bedroom-apartment-to-rent-in-glasford-street-london-sw17-16793/?x=1") == "kfh:16793"
    assert cl.advert_key("https://search.savills.com/property-detail/GBPUREPUL250006L") == "savills:gbpurepul250006l"
    assert cl.advert_key("https://www.rightmove.co.uk/properties/1") is None
    # agents no script can read: a dated entry written by hand counts for HAND_DAYS
    ch = "https://www.chestertons.co.uk/properties/22346923/lettings/AFL120006"
    real = dict(cl._said)
    cl._said.clear()
    cl._said.update({"chestertons:22346923": ["taken", "Under offer", "2026-12-19"]})
    try:
        assert cl.agent_said(ch, "2026-12-25") == "let" and cl.agent_said(ch, "2027-02-01") is None
        cl._said["chestertons:22346923"][2] = datetime.date.today().isoformat()
        assert cl.verdict(ch, 403, ch, "") == "let" and cl.verdict(ch, 404, ch, "") == "let"  # deleted after letting: still let
        assert cl.verdict("https://www.chestertons.co.uk/properties/1/lettings/X", 404, "", "") == "removed"
        # a feed agent: taken stands for TAKEN_DAYS even when its list can't be read; live needs a fresh read
        w = wk.format("noyna-road", "TOO260608")
        cl._said.update({"_read": {"winkworth": "2026-12-01"}, "winkworth:too260608": ["taken", "Let Agreed", "2026-12-01"],
                         "winkworth:too260700": ["live", "Available", "2026-12-01"]})
        assert cl.agent_said(w, "2026-12-20") == "let" and cl.agent_said(w, "2027-01-05") is None
        assert cl.agent_said(wk.format("glasford-street", "TOO260700"), "2026-12-03") == "live"
        assert cl.agent_said(wk.format("glasford-street", "TOO260700"), "2026-12-20") is None
    finally:
        cl._said.clear()
        cl._said.update(real)


def test_photo_dupes():
    """photo_dupes pairs up vague adverts with no street or position, and never matches a home's email photo with itself."""
    import photo_dupes as pd
    otm = {"id": "onthemarket-1", "title": "Putney, London, SW15", "rent": 3600, "beds": 4, "status": "new", "added": "2026-11-16",
           "loc": [51.4507, -0.2197], "links": ["https://www.onthemarket.com/details/1/"], "photos_seen": ["https://x/otm.jpg"]}
    opr = {"id": "openrent-2", "title": "Putney, SW15", "rent": 3600, "beds": 4, "status": "new", "added": "2026-11-16",
           "links": ["https://www.openrent.co.uk/2"]}
    zoo = dict(opr, id="zoopla-3", title="Putney, London SW15", links=["https://www.zoopla.co.uk/to-rent/details/3/"])
    far = dict(opr, id="openrent-4", title="Tooting, SW17")
    dear = dict(opr, id="openrent-5", rent=3900)
    old = dict(opr, id="openrent-6", added="2026-10-01")
    pairs = {(a["id"], b["id"]) for a, b in pd.candidates([otm, opr, zoo, far, dear, old])}
    assert ("onthemarket-1", "openrent-2") in pairs and ("onthemarket-1", "zoopla-3") in pairs and ("openrent-2", "zoopla-3") in pairs, pairs
    assert not any({"openrent-4", "openrent-5", "openrent-6"} & set(p) for p in pairs), pairs
    assert pd.district({"title": "Links Road", "links": ["https://www.openrent.co.uk/x-links-road-sw17/9"]}) == "sw17"
    # Two different flats on one street. A has an email photo and a readable gallery, B's gallery can't be read:
    # A's email photo matches A's own gallery, which must not count as a match with B.
    a = {"id": "onthemarket-7", "title": "Colebrook Close, SW15", "rent": 3600, "beds": 4, "status": "new", "added": "2026-11-12",
         "links": ["https://www.onthemarket.com/details/7/"], "photos_seen": ["https://x/a.jpg"]}
    # (B's beds aren't known, so the pair isn't a tight twin, which would merge whatever the photos.)
    b = {"id": "zoopla-8", "title": "Colebrook Close, SW15", "rent": 3600, "beds": None, "status": "new", "added": "2026-11-16",
         "links": ["https://www.zoopla.co.uk/to-rent/details/8/"]}
    import json
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "l.json"
        json.dump([a, b], open(f, "w", encoding="utf-8"))
        real = pd.CACHE, pd.advert_hashes, pd.image_hash
        pd.CACHE = Path(d) / "photos.json"
        pd.advert_hashes = lambda u, cache: ["00000000000000ff"] * 5 if "onthemarket" in u else None
        pd.image_hash = lambda u, cache: "00000000000000ff"
        try:
            pd.main(False, f)
        finally:
            pd.CACHE, pd.advert_hashes, pd.image_hash = real
        assert len(json.load(open(f, encoding="utf-8"))) == 2, "merged a home with a different one on its own email photo"
    # Tight twins: one home listed by two agents, each with its own photo shoot (Colebrook Close, 5 Dec).
    c1 = {"id": "onthemarket-10", "title": "Colebrook Close, Putney, SW15 3HZ", "rent": 3600, "beds": 4, "loc": [51.45048, -0.21915]}
    c2 = dict(c1, id="onthemarket-11", title="Colebrook Close, Putney, SW15", loc=[51.450711, -0.219601])
    vague = dict(c1, id="onthemarket-12", title="Putney, London, SW15", loc=[51.450703, -0.21967])
    assert pd.tight_twin(c1, c2) and pd.tight_twin(c1, vague) and pd.tight_twin(c2, vague)
    assert not pd.tight_twin(c1, dict(c2, rent=3700))                      # Deeside Road: 100 apart, left undecided
    assert not pd.tight_twin(c1, dict(c2, beds=5)) and not pd.tight_twin(c1, dict(c2, beds=None))
    assert not pd.tight_twin(c1, dict(c2, loc=[51.4560, -0.2196]))         # same street name, 600 m away
    assert not pd.tight_twin(c1, dict(c2, title="Everington Street, W6"))  # two streets, however close the pins
    assert not pd.tight_twin(c1, dict(vague, loc=[51.4515, -0.2196]))      # no street and 110 m away
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "l.json"
        homes = [dict(h, status="new", added="2026-11-1%d" % i, links=["https://www.onthemarket.com/details/1%d/" % i])
                 for i, h in enumerate([c1, c2, dict(c2, id="onthemarket-13", rent=3700)])]
        json.dump(homes, open(f, "w", encoding="utf-8"))
        real = pd.CACHE, pd.advert_hashes
        pd.CACHE = Path(d) / "photos.json"
        shoots = {"10": ["0000000000000000"] * 5, "11": ["ffffffffffffffff"] * 5, "12": ["00ff00ff00ff00ff"] * 5}
        pd.advert_hashes = lambda u, cache: shoots[u.rstrip("/")[-2:]]
        try:
            pd.main(False, f)
        finally:
            pd.CACHE, pd.advert_hashes = real
        left = json.load(open(f, encoding="utf-8"))
        assert [h["id"] for h in left] == ["onthemarket-10", "onthemarket-13"], [h["id"] for h in left]  # the twin merged
        assert not any(h.get("not_same") for h in left), "same street, different photos: undecided, never 'different'"
    # Two agents, two photo shoots, two street names, pins 720 m apart: Oakhill Court / Upper Richmond Road (23 Dec).
    import floor_size as fs
    oak = {"id": "foxtons-1", "title": "Oakhill Court", "rent": 3500, "beds": 4, "baths": 1, "loc": [51.4588519, -0.2085097],
           "links": ["https://www.rightmove.co.uk/properties/1"], "status": "new", "added": "2026-10-08",
           "prices": [["2026-10-08", 4000, "rightmove"], ["2026-11-04", 3750, "rightmove"], ["2026-12-03", 3500, "rightmove"]]}
    urr = dict(oak, id="rightmove-2", title="Upper Richmond Road", loc=[51.4611202, -0.2182336], added="2026-10-06",
               links=["https://www.rightmove.co.uk/properties/2"],
               prices=[["2026-10-06", 4000, "rightmove"], ["2026-11-04", 3750, "rightmove"], ["2026-12-03", 3550, "rightmove"]])
    other = dict(oak, id="rightmove-3", title="Disraeli Road", loc=[51.4609, -0.2131], links=["https://www.rightmove.co.uk/properties/3"],
                 prices=[["2026-10-01", 3500, "rightmove"]])
    assert pd.far(oak, urr) and not pd.far(c1, c2)
    assert (urr, oak) in list(pd.candidates([oak, urr])) and not list(pd.candidates([oak, dict(urr, loc=[51.4700, -0.2182])]))
    assert pd.moves(urr) == {"2026-11-04": 3750, "2026-12-03": 3550}
    assert "same days" in pd.fact_twin(oak, urr)                                  # cut together on 4 Nov and 3 Dec
    assert pd.fact_twin(oak, dict(urr, prices=urr["prices"][:2])) is None         # one shared day is a coincidence
    assert pd.fact_twin(oak, other) is None and pd.fact_twin(oak, dict(urr, baths=2)) is None
    assert pd.fact_twin(oak, dict(urr, rent=3700)) is None and pd.fact_twin(oak, dict(urr, beds=5)) is None
    real_rooms = fs.rooms_of, fs.agent_of
    firms = {"1": "foxtons", "2": "dexters", "3": "foxtons"}
    fs.agent_of = lambda u: firms.get(u[-1], "")
    plans = {"1": [[4.88, 3.81], [4.42, 4.12], [4.42, 3.66], [4.42, 3.28], [3.66, 3.35], [2.97, 2.06]],
             "2": [[4.91, 3.68], [4.41, 3.98], [4.41, 3.66], [4.27, 3.29], [3.77, 3.64], [3.0, 2.11]],
             "3": [[5.2, 3.9], [4.0, 3.1], [3.6, 2.9], [3.5, 2.4], [2.6, 2.2]]}
    fs.rooms_of = lambda u: plans.get(u[-1], [])
    try:
        quiet = dict(urr, prices=[], baths=None, rent=3540)
        assert "rooms" in pd.fact_twin(oak, quiet) and pd.fact_twin(oak, other) is None
        assert pd.fact_twin(oak, dict(quiet, rent=3700)) is None                  # the flat upstairs, at another rent
        firms["2"] = "foxtonsputney"  # one firm with both live: two maisonettes of one estate (Ibsley Gardens / Alton Road)
        assert pd.fact_twin(oak, quiet) is None
        firms["2"] = ""               # a firm we couldn't read: not merged on rooms
        assert pd.fact_twin(oak, quiet) is None
        firms["2"] = "dexters"
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "l.json"
            json.dump([oak, dict(urr, prices=[]), other], open(f, "w", encoding="utf-8"))
            real = pd.CACHE, pd.advert_hashes
            pd.CACHE = Path(d) / "photos.json"
            pd.advert_hashes = lambda u, cache: [("%016x" % (int(u[-1]) * 0x1111111111111111))] * 6  # three photo shoots
            try:
                pd.main(False, f)
            finally:
                pd.CACHE, pd.advert_hashes = real
            left = json.load(open(f, encoding="utf-8"))
            assert [h["id"] for h in left] == ["rightmove-2", "rightmove-3"], [h["id"] for h in left]
            assert not any(h.get("not_same") for h in left), "far apart with different photos: never marked different"
    finally:
        fs.rooms_of, fs.agent_of = real_rooms


def test_floor_size():
    """floor_size.py: what a floorplan's words, an advert's size box and a home's several adverts add up to."""
    import floor_size as fs
    says = fs.plan_says
    # the words rapidocr read off real plans on 23 Dec 2026
    assert says("BRATHWAYROAD,SW18 | Approx.grossinternalarea | 1437SqFt./133.4SqM. | 128SqFt./11.9SqM.ReducedHeadroom/Eaves | "
                "76SqFt./7.1SqM.Shed | 1641SqFt./152.4SqM.IncludingReducedHeadroom/Eaves&Shed | Shed | 12'0x6'6") == 1437  # not the shed's total
    assert says("ApproximateGrossInternalArea=111.3sqm/1198sqft | EavesStorage/ReducedHeadroom=9.8sqm/105sqft | Total=121.1sqm/1303sqft | "
                "27.2sqm/293sqft | 39.9sqm/429sqft | Ground Floor | 44.2sqm/476sqft") == 1198
    assert says("Approximate Gross Internal Area(excluding reduced headroom/eaves / outbuildings) | Ground floor=611 sq.ft.(56.8 sq.m.) | "
                "First floor =594 sq.ft.(55.2 sq.m.) | Second floor = 307 sq.ft. (28.5 sq. m.) | Total =1587sq.ft.(147.5 sq.m.)") == 1587  # not a floor
    assert says("Total area (approx.): 139.7 sq. m (1,503.7 sq. ft) | (Excluding Eaves)") == 1504
    assert says("Total area: approx. 61.4 sq. metres (660.9 sq. feet) | Flat 2") == 661
    assert says("TOTALVISTA | 164.53SqM-1771SqFt") == 1771
    assert says("APPROXIMATEGROSSINTERNALAREA | GARDEN | 222SQM2390SQFT | 21.79x6.39M") == 2390
    assert says("APPROXIMATEGROSSINTERNALAREA | 222SQM72390SQFT") is None      # a "/" read as a 7: the two units no longer agree
    assert says("Total area 1,304 sq ft | Bedroom 3.44m x 3.42m") is None       # sq ft alone, nothing to check it against
    assert says("Bedroom | 4.4m x 2.8m | Garden") is None
    assert says("GroundFloor | FirstFloor | ApproximateFloorArea | ApproximateFloorArea | 987sq.ft | 885sq.ft | (91.72 sq.m) | (82.17 sq.m)") == 1872  # floors, no total
    assert says("Terrace area (approx.): 7.8 sq. m (83.9 sq. ft)") is None      # too small to be the home
    rm = "https://www.rightmove.co.uk/properties/94312734"
    assert fs.stated(rm, 'data-testid="info-reel-SIZE-text"><p class="Z7">1,147 sq ft</p>') == 1147
    assert fs.stated(rm, 'data-testid="info-reel-SIZE-text"><p class="Z7">1 sq ft</p>') is None  # typed in wrong by the agent
    assert fs.stated("https://www.onthemarket.com/details/20408114/", '"minimumAreaSqM":121,"minimumAreaSqFt":1304') == 1304
    assert fs.stated("https://www.zoopla.co.uk/to-rent/details/74671724/", '{"@type":"PropertyValue","name":"Floor size","value":"1,147 sq. ft"}') == 1147
    assert fs.stated("https://www.openrent.co.uk/1", "approximately 1,304 sq ft of accommodation") is None  # only the size box counts
    # only the advert's own plan, never one from the "similar homes" strip
    page = ('"https://media.rightmove.co.uk/property-floorplan/84c3ab1f7/94312734/84c3ab1f76217482c825999ef6224de9.png" '
            '"https://media.rightmove.co.uk/property-floorplan/aaaa/11111111/bbbb.jpeg" https://media.rightmove.co.uk/dir/property-floorplan/84c3ab1f7/94312734/84c3_max_296x197.png')
    assert fs.plans(rm, page) == ["https://media.rightmove.co.uk/property-floorplan/84c3ab1f7/94312734/84c3ab1f76217482c825999ef6224de9.png"]
    assert fs.plans("https://www.zoopla.co.uk/to-rent/details/1/", r'floorPlan\":{\"image\":[{\"caption\":null,\"filename\":\"b635e2.jpg\"}],\"pdf\":null}') == ["https://lc.zoocdn.com/b635e2.jpg"]
    assert fs.plans("https://www.zoopla.co.uk/to-rent/details/1/", r'floorPlan\":{\"image\":null,\"pdf\":null}') == []
    # a home's adverts: plans before size boxes, the commonest figure, the smaller on a tie
    assert fs.pick([("box", 947), ("plan", 1254), None]) == 1254
    assert fs.pick([("plan", 1504), ("plan", 1587)]) == 1504
    assert fs.pick([("box", 1300), ("box", 1304), ("box", 1304)]) == 1304
    assert fs.pick([None, None]) is None and fs.pick([]) is None
    # rooms: metres when the plan gives them (a side must carry its "m": "6.9 x 6.6" is a misread 9'9 x 6'9), else feet
    fox = fs.rooms_on("N | BEDROOM3 | MAINBEDROOM | 14'6 x 10'9 | 16'0 x 12'6 | 4.42m x 3.28m | 4.88m x 3.81m | BALCONY | KITCHEN | 12'0 x 11'0 | "
                      "RECEPTIONROOM | 3.66m x 3.35m | 14'6 x 13'6 | 4.42m x 4.12m | BEDROOM4 | 6.9 x 6.6 | 2.97m x 2.06m | BEDROOM2 | 14'6 x 12'0 | 4.42m x 3.66m")
    dex = fs.rooms_on("Bedroom | Reception Room | 4.27m x 3.29m | 4.91m x3.68m | (14'0 x 10'10) | (16'1 x 12'1) | Balcony | Kitchen | 3.77mx3.64m | "
                      "Bedroom | (12'4 x 11'11) | 4.41m x 3.98m | (14'6 x 13'1) | Bedroom | 3.00mx2.11m | (9'10 x6'11) | Bedroom | 4.41mx3.66m | (14'6 x 12'0)")
    assert fox == [[4.88, 3.81], [4.42, 4.12], [4.42, 3.66], [4.42, 3.28], [3.66, 3.35], [2.97, 2.06]] and len(dex) == 6
    assert fs.same_rooms(fox, dex) and fs.same_rooms(dex, fox)                    # Oakhill Court, drawn by Foxtons and by Dexters
    assert fs.rooms_on("(14'0 x 10'10) | (16'1 x 12'1) | 12'4 x 11'11 | 9'10 x6'11")[0] == [4.9, 3.68]
    assert not fs.same_rooms(fox, [[5.2, 3.9], [4.0, 3.1], [3.6, 2.9], [3.5, 2.4], [2.6, 2.2]])
    assert not fs.same_rooms(fox[:3], dex[:3]) and not fs.same_rooms(fox, dex + [[3.0, 3.0]] * 6)   # too few rooms; too many left over
    assert not fs.same_rooms(fox, []) and not fs.same_rooms(None, None)
    assert fs.agent("https://www.rightmove.co.uk/properties/1", '<a href="/estate-agents/agent/Kinleigh-Folkard-and-Hayward---Lettings/Putney-1.html">') == "kinleighfolkardhayward"
    assert fs.agent("https://www.onthemarket.com/details/1/", '"companyName":"Kinleigh Folkard &amp; Hayward","websiteUrl"') == "kinleighfolkardhayward"
    assert fs.agent("https://www.onthemarket.com/details/1/", r'"companyName":"Marsh \u0026amp; Parsons","websiteUrl"') == "marshparsons"
    assert fs.agent("https://www.zoopla.co.uk/to-rent/details/1/", '"companyName":"Foxtons"') == ""
    assert fs.agent_of("https://www.foxtons.co.uk/properties-to-rent/sw15/x") == "foxtons" and fs.agent_of("https://www.openrent.co.uk/1") == ""


if __name__ == "__main__":
    main()
