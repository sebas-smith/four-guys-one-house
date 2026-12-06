"""Journey times from each live home to our workplaces (data/workplaces.json).

Usage: python scripts/commutes.py [--all] [--file listings.json]

Public transport times come from TfL's Journey Planner (door to door, arriving 09:00 on a Wednesday);
Wentworth is a drive, timed by the public OSRM router (no traffic, so rush hour takes longer). Saved
on each home as `commute`: {"lcp": 38, "tritax": 35, "q5": 31, "wentworth": 41} in minutes. Needs the
home's position (`loc`, from stations.py). Only live homes without times are done unless --all.

`commute_traffic`: {"wentworth": 55} is the same drive with the usual traffic for that day and hour
(arriving 09:00 on a Wednesday, or the workplace's "arrive" time), from TomTom's router. It needs the
repo secret TOMTOM_KEY (Seb's, free for 2,500 requests a day); without it the step is skipped.

Two more ways for the public transport workplaces, from the same planner (its "moderate" rider; a Lime
e-bike is a little faster, finding and parking one a little slower):
`commute_cycle`: {"lcp": 38} minutes cycling all the way;
`commute_lime`: {"lcp": [49, "East Putney", 5, "Tube"]} riding a hire bike to a station and leaving it
there: total minutes, the station, minutes on the bike, what you take from there.
"""
import datetime as dt
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LISTINGS = ROOT / "data" / "listings.json"
WORKPLACES = ROOT / "data" / "workplaces.json"
UA = "four-guys-one-house/1.0 (github.com/sebas-smith/four-guys-one-house)"
CLOSED = {"gone", "no"}
# TfL allows about 50 requests a minute without a key and 500 with one (free, api-portal.tfl.gov.uk; ours is
# the repo secret TFL_APP_KEY). Without it everything still works, slowly.
TFL_KEY = os.environ.get("TFL_APP_KEY", "").strip()
TOMTOM_KEY = os.environ.get("TOMTOM_KEY", "").strip()
LIME_RIDE = 20  # a hire-bike ride to a station is at most this many minutes
TFL_WAIT = 0.5 if TFL_KEY else 1.3  # the journey planner is also limited per address, whatever the key


def get(url):
    if TFL_KEY and "api.tfl.gov.uk" in url:
        url += "&app_key=" + TFL_KEY
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=40) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001 - rate limits and busy servers: wait and retry
            if getattr(e, "code", None) in (400, 404):  # TfL: no journey found
                return {}
            if getattr(e, "code", None) == 429:  # asked too fast: wait as long as we're told to
                time.sleep(min(int(e.headers.get("Retry-After") or 60), 300) + 5)
                continue
            time.sleep(5 * 2 ** attempt)
    return {}


def wednesday():
    """Next Wednesday, so the planner uses a normal weekday timetable."""
    today = dt.date.today()
    return (today + dt.timedelta(days=(2 - today.weekday()) % 7 or 7)).strftime("%Y%m%d")


def transit(a, b, day):
    d = get(f"https://api.tfl.gov.uk/Journey/JourneyResults/{a[0]},{a[1]}/to/{b[0]},{b[1]}?date={day}&time=0900&timeIs=Arriving")
    times = [j["duration"] for j in d.get("journeys", [])]
    time.sleep(TFL_WAIT)
    return min(times) if times else None


RIDES = {"tube": "Tube", "national-rail": "train", "overground": "Overground", "elizabeth-line": "Elizabeth line",
         "bus": "bus", "dlr": "DLR", "tram": "tram"}


def by_bike(journey):
    """("cycle", minutes) for a ride all the way, ("lime", [minutes, station, ride minutes, "Tube"]) for a
    ride to a station, or None if there's no bike in it."""
    legs = journey.get("legs", [])
    ride = next((l for l in legs if l["mode"]["id"] == "cycle"), None)
    if not ride:
        return None
    after = []
    for l in legs:
        name = RIDES.get(l["mode"]["id"])
        if name and name not in after:
            after.append(name)
    if not after:
        return "cycle", journey["duration"]
    if ride["duration"] > LIME_RIDE or after == ["bus"]:  # not "to a station": most of the way by bike, or on to a bus
        return None
    stop = (ride.get("arrivalPoint") or {}).get("commonName") or "the station"
    return "lime", [journey["duration"], stop, ride["duration"], " and ".join(after)]


def bike(a, b, day):
    """{"cycle": minutes, "lime": [...]} with the fastest of each kind the planner offers; None if it didn't answer."""
    url = f"https://api.tfl.gov.uk/Journey/JourneyResults/{a[0]},{a[1]}/to/{b[0]},{b[1]}?date={day}&time=0900&timeIs=Arriving&bikeProficiency=Moderate"
    d = get(url + "&cyclePreference=LeaveAtStation")
    time.sleep(TFL_WAIT)
    if "journeys" not in d:
        return None
    found = [w for w in map(by_bike, d["journeys"]) if w]
    # asked on its own, the ride all the way is often a few minutes quicker than the one offered beside the others
    found += [w for w in map(by_bike, get(url + "&mode=cycle&cyclePreference=AllTheWay").get("journeys", [])) if w]
    time.sleep(TFL_WAIT)
    out = {}
    for kind in ("cycle", "lime"):
        ways = sorted((v for k, v in found if k == kind), key=lambda v: v if kind == "cycle" else v[0])
        out[kind] = ways[0] if ways else None
    return out


def drive(a, b):
    d = get(f"https://router.project-osrm.org/route/v1/driving/{a[1]},{a[0]};{b[1]},{b[0]}?overview=false")
    time.sleep(1.1)
    return round(d["routes"][0]["duration"] / 60) if d.get("routes") else None


def drive_traffic(a, b, day, arrive="09:00"):
    """Minutes by car arriving at that time on that day, with TomTom's historic traffic; None without a key or an answer."""
    if not TOMTOM_KEY:
        return None
    when = f"{day[:4]}-{day[4:6]}-{day[6:]}T{arrive}:00"
    d = get(f"https://api.tomtom.com/routing/1/calculateRoute/{a[0]},{a[1]}:{b[0]},{b[1]}/json?key={TOMTOM_KEY}"
            f"&arriveAt={when}&travelMode=car&traffic=true&routeType=fastest")
    time.sleep(0.3)
    return round(d["routes"][0]["summary"]["travelTimeInSeconds"] / 60) if d.get("routes") else None


def main(redo, path=LISTINGS):
    listings = json.load(open(path, encoding="utf-8"))
    places = json.load(open(WORKPLACES, encoding="utf-8"))
    day, done = wednesday(), 0
    try:
        for home in listings:
            if home.get("status") in CLOSED or not home.get("loc"):
                continue
            have, cycle, lime, changed = home.get("commute") or {}, home.get("commute_cycle") or {}, home.get("commute_lime") or {}, False
            busy = home.get("commute_traffic") or {}
            for p in places:
                b = (p["lat"], p["lon"])
                if redo or have.get(p["id"]) is None:
                    minutes = drive(home["loc"], b) if p["mode"] == "drive" else transit(home["loc"], b, day)
                    if minutes is not None:
                        have[p["id"]], changed = minutes, True
                if p["mode"] == "drive" and TOMTOM_KEY and (redo or busy.get(p["id"]) is None):
                    minutes = drive_traffic(home["loc"], b, day, p.get("arrive", "09:00"))
                    if minutes is not None:
                        busy[p["id"]], changed = minutes, True
                if p["mode"] != "drive" and (redo or p["id"] not in cycle or p["id"] not in lime):
                    ride = bike(home["loc"], b, day)
                    if ride:  # a None inside is kept: asked, and the planner offered no such journey
                        cycle[p["id"]], lime[p["id"]], changed = ride["cycle"], ride["lime"], True
            if changed:
                home["commute"] = have
                home["commute_cycle"], home["commute_lime"] = cycle, lime
                if busy:
                    home["commute_traffic"] = busy
                done += 1
                if done % 20 == 0:
                    print(f"... {done} homes")
                    json.dump(listings, open(path, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    finally:
        json.dump(listings, open(path, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(f"commute times added to {done} homes")


if __name__ == "__main__":
    args = sys.argv[1:]
    main("--all" in args, Path(args[args.index("--file") + 1]) if "--file" in args else LISTINGS)
