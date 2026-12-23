# Four Guys One House

Shared list of whole 4-bed rentals in south-west London for four of us, moving around January 2027.
Target £4,000/month (£1,000 each), max £4,800 (£1,200 each), before bills.

Site: https://sebas-smith.github.io/four-guys-one-house/

## Search scope

- Areas: Putney, Southfields, Earlsfield, Wandsworth, Tooting, Balham, Wimbledon, Raynes Park,
  Clapham (SW4), Battersea (to the river, with Battersea Park and the Power Station), Fulham,
  Hammersmith, Shepherd's Bush (all of W12, with East Acton and Old Oak), Chiswick (all of W4, with
  Bedford Park and Strand-on-the-Green).
- The SW12 streets off King's Avenue (Copthorne Avenue, Lexton Gardens), even when the advert says Streatham Hill (15 Dec).
- Roehampton too. Edges inside the drawn area (West Kensington/Barons Court W14) are fine, and so are
  Stockwell (SW9) and Pimlico (SW1V) homes the OpenRent radius picks up (agreed 3 Nov).
- Excluded: Isleworth, Osterley, New Malden, Hounslow, Twickenham, Whitton, Brixton, Streatham
  (TW, KT3, SW2, SW16 and SE postcodes), and Acton W3 and Notting Hill W10/W11 at the drawn area's edge.
  North and east London too (N, NW and E postcodes, Tottenham): agents sometimes pin those adverts inside our area.
  The check reads the title and the postcode in an advert link's path (OpenRent: `...-mitcham-lane-sw16/3037368`).
- Rent cuts can take a home below £3,000; it stays on the list (agreed 3 Nov).
- Whole property, 4+ bedrooms, £3,000 to £5,000 pcm tracked (recommend up to £4,800).

## How it works

- `data/listings.json` is the whole list. One object per home.
- `index.html`, `app.js`, `style.css` are a static page that reads it. No build step.
- Every evening a ChatGPT scheduled task searches the portals and agents, generates a CSV with code,
  and commits it as `sweeps/YYYY-MM-DD.csv`. `.github/workflows/sweep.yml` then runs
  `scripts/merge_sweep.py --pending`, which merges every sweep CSV that's new or was rewritten
  (hashes in `data/merged_sweeps.json`): it adds new homes, updates prices, fills blank fields and
  marks let homes gone. The other two workflows run the same catch-up, so a sweep run GitHub drops
  from the shared queue still gets merged. It never overrides a status one of us set. The git
  history shows what changed each day.
- Every morning `.github/workflows/check.yml` runs `scripts/check_live.py` (cron 05:00 UTC; GitHub
  actually starts it around 11:00–13:00 UTC), which opens each live home's adverts and marks it gone
  when they're all let agreed, under offer or taken down. Adverts that are down while another is live
  are listed in `down`: the site skips them for the main link, `same_home` treats a new advert for the
  same street, beds and rent as a relist, and their site's old price stops counting. Let agreed on one
  site while live on another sets an `off_market` warning, unless the same site has a live advert (an
  agent's relist). It reads the rent each live Rightmove and OnTheMarket advert asks and shows the lowest
  (a price over 25% from the shown rent is printed and ignored), so stale prices correct themselves.
  Its last line counts homes that went, came back, got a let warning or a new rent, and adverts it
  couldn't read. The sweep workflow runs it on the homes it just
  added. Foxtons leaves let adverts up too: its page JSON says `DOW`/`EXC` when let, and only a
  redirect to `#gone` counts as taken down. OnTheMarket leaves withdrawn adverts up ("no longer on the
  market"): its page data says `"status":"retracted"`. A short page or a captcha/rate-limit page counts
  as unknown, never "removed". While it reads an advert it also saves the home's main photo (`photo`).
  Rightmove and OnTheMarket work from GitHub; Zoopla, OpenRent and Jacksons/Hamptons-style agent
  sites block it, so those links are skipped (the last log line counts unread adverts by site). When
  every advert it can read is down but others couldn't be read, the home isn't marked gone: it stays
  listed with an `off_market` warning ("... advert not checked yet", `unconfirmed: true`, and
  `unconfirmed` holding the first day) and goes into `data/recheck.json`, which the ChatGPT sweep opens
  each evening. A sweep row saying live clears the warning (`merge_sweep.py`); saying let marks it gone;
  after 5 days (`HOLD_DAYS`) with neither, it's marked gone. A sweep saying live also sets `sweep_live`; for the
  next 2 days (`VOUCH_DAYS`) the morning check leaves such a home clean and only lists it again in
  `data/recheck.json` (`recheck`), so a home that's live only on Zoopla doesn't get the warning every morning.
  While it reads a live advert it also notes the furnishing (`furnished`): Rightmove's "Furnish type",
  OnTheMarket's letting details, Zoopla's and Foxtons' page data, OpenRent's table. Adverts for one home often
  disagree, so the most furnished answer wins. `stations.py` reads it for a new home at once; the sweep CSV's
  optional `furnished` column fills homes GitHub can't read (Zoopla- or agent-only).
  When the portal's field is empty or "Ask agent" it falls back to the advert's own tags, bullets and
  description ("offered fully furnished"). It reads the move-in date the same way (`available`: a date, or
  "Now" when the advert says now or the date has passed; the answer most adverts give, earliest on a tie).
  It also reads the floor size (`sqft`) through `scripts/floor_size.py`: first off the advert's floorplan image
  (Rightmove, OnTheMarket, Zoopla, Foxtons), read with OCR (`rapidocr-onnxruntime`, a pip package with its own
  models) and only believed when the plan gives the area in both sq ft and sq m and the two agree; else from the
  advert's own size box. Where a plan gives the gross internal area and a bigger total with eaves, a shed or a
  garage, the first is used. The plan beats the box because agents type the box in (some say "1 sq ft"). Each plan
  is read once (`data/floorplans.json`: plan address -> sq ft, 0 for "says nothing usable"). On 23 Dec 2026, 88 of
  135 active homes got a size (75 from a plan, 13 from a box); the rest have no plan and no box (32 on the portals,
  13 only on OpenRent or an agent's site), and show none. `python scripts/floor_size.py <plan address or file>`
  prints what one plan says. The same reading keeps each plan's room measurements in `data/rooms.json` (per plan
  the rooms in metres, per advert its plans), which `photo_dupes.py` uses to spot one home listed by two agents.
  If the OCR package is missing the check carries on without plans and says so.
- `scripts/agent_feeds.py` runs with the email reader and adds Marsh & Parsons homes straight from its
  website (many never reach the portals), keeping only those inside the drawn area. Its rents are
  weekly whole pounds, so £1,154 pw is read as £5,000, not £5,001.
  It also reads the whole 4+ bed lettings list of Winkworth, Foxtons, KFH, Dexters, Savills, Douglas & Gordon
  and James Anderson (about 2 minutes, once in each 3-hour slot). A live advert in the area is linked to the
  home it matches (same street, beds and rent, within 600 m; or no street and pins within 60 m) or added as a
  new home. What each agent says about its own adverts goes in `data/agent_status.json`, and `check_live.py`
  goes by it: **a home its own agent calls let, let agreed or under offer comes off the list even while a
  portal still shows it** (portals lag by days), unless that agent has another advert for it live (a relist).
  "Taken" stands for 30 days from the day it was first seen. A taken advert is only matched to a home listed
  on or before that day, with the same street, beds and rent, because agents leave old lets up for months.
  Hamptons, John D Wood, Chestertons, Jacksons, Barnard Marcus and Kerr & Co sit behind a browser check no
  script gets past. For Chestertons, Hamptons and Jacksons a status can be written into
  `data/agent_status.json` by hand (`"chestertons:<advert number>": ["taken", "Under offer", "2026-12-19"]`,
  or `"live"`); it counts for 30 days. A site that can't be read rests for about 3 hours and fails the
  Action only after 2 days.
- `scripts/stations.py` adds the nearest station and walk time. It takes the home's position from the
  advert's map pin (`check_live.coords`: Rightmove, OnTheMarket, Zoopla, OpenRent, schema.org on Foxtons
  and agents), and only falls back to looking up the street on OpenStreetMap, which misses streets like
  "High Street, SW18" or titles with no street. `scripts/dedupe.py` merges duplicates.
  Two adverts on the same portal are only merged into one home when one of the home's adverts is
  already down and the new one has the same street, beds and rent within £50 (a relist); otherwise a
  street often has several similar homes at one price. A sweep row's links that already belong to
  another home stay there. Hamptons links are matched on their P-reference (`P328691`), which survives
  a relist; the property number doesn't. When the drawn area grows, alerts only email adverts listed after that, so
  search the whole area once for homes already on the market (done 31 Oct for Rightmove).
  `scripts/photo_dupes.py` catches what that rule lets through (an agent's relist under a new advert
  number, a second agent's advert): for live homes on the same street or within 250 m, same beds, rent
  within 8%, it compares the advert photos by difference hash (cached in `data/photos.json`). 3+ photos
  in common (2 for small galleries) merges them; 4+ photos each with at most 1 in common records both in
  `not_same`; when a gallery can't be read (Zoopla and OpenRent block GitHub), the listing photo saved from
  its alert email (`photos_seen`, also used as the site's photo) counts if it's near-identical and the rents are within
  £50; anything else is retried next run. The alerts and sweep workflows run it after `stations.py`.
  Adverts with no street and no readable map pin ("Putney, SW15": an OpenRent listing that's also sent to Zoopla
  and OnTheMarket arrives as three such emails) are also compared when they share a postcode district, are
  within £50 and were added within 14 days (`vague_twin`). GitHub can't place or open Zoopla and OpenRent
  adverts, so run `python scripts/stations.py` then `python scripts/photo_dupes.py` on a home computer now and
  then: there both sites can be read, and anything GitHub left as "couldn't tell" gets settled.
  Two agents' adverts for one home can have different photos, differently drawn floorplans, different street
  names and map pins far apart (Oakhill Court by Foxtons and "Upper Richmond Road" by Dexters, 720 m apart, were
  one flat: 23 Dec). So every live pair with the same beds, rent within 8% and pins within 1 km is compared too,
  and merged on either of two facts (`fact_twin`): the rooms on their floorplans measure the same (each side
  within 20 cm, all but one room, at least four: `floor_size.same_rooms`), or their rents were changed on the
  same two or more days to the same figures (same baths). Either way the rents must now be within £50, because
  flats stacked in one block measure the same too; and the very same drawing on two adverts live on one portal is
  not merged (one agent letting two flats of one block). No advert is opened for these far-apart pairs (only
  photos already read count), and they are never marked different.
  `scripts/split_merged.py` was a one-off (25 Oct) that split homes merged by mistake.
- `scripts/commutes.py` runs after `stations.py` and times each live home's journey to our workplaces
  (`data/workplaces.json`: LCP on Wigmore Street, Tritax in Soho, Q5 in Westminster by public transport
  from TfL's Journey Planner, arriving 09:00 on a Wednesday; Wentworth Club by car from the public OSRM
  router, no traffic). `commute_traffic` is the Wentworth drive in the usual
  traffic (TomTom, arriving 09:00 on a Wednesday; needs the repo secret `TOMTOM_KEY`). `commute_cycle` (cycling all the way) and `commute_lime` (a hire bike to a
  station, then on: `[minutes, station, minutes on the bike, what you take]`) are two more ways, also from TfL. The optional repo secret
  `TFL_APP_KEY` (free from api-portal.tfl.gov.uk) is passed to it by the workflows. `scripts/rail_lines.py` made `data/lines.json` (Tube, Overground, Elizabeth line,
  tram, DLR and National Rail track from OpenStreetMap) for the map; rerun it only if a line opens or the
  area grows.

## Alert emails

Portal alerts go straight to the bot Gmail, 4guysonehouse@gmail.com (no Google Group: nobody wanted
the emails). Housemates can read that inbox through Gmail delegation. About every 10 minutes (each run starts the next one itself, the `again` job; GitHub's own schedule only fires a few times a day and is kept as a restart), `.github/workflows/alerts.yml` runs
`scripts/ingest_alerts.py`. That reads the bot inbox, adds any new Rightmove, Zoopla, OnTheMarket or
OpenRent listing link to `data/listings.json`, and commits. Forward any listing email to the bot
address and it gets added too.

If a portal alert email can't be read (no listing links, or links but no price or beds by any of
them: the portal changed its layout), the Action fails once and GitHub emails the repo owner. An emailed
price change for an advert we have is applied even when we have no earlier price from that portal (it's
compared with the home's current rent). Marketing newsletters from the portals are skipped. Emails are
recorded in `data/processed_emails.json` by Message-ID plus subject, since Zoopla sends its "New listings"
and "Price reduced" emails with one Message-ID. If a
tracking link can't be followed, the email is left for the next run. Parser tests:
`python scripts/test_ingest.py`; it runs on real alert emails saved in `tests/emails/` (27 Oct,
with headers, account links and tracking query strings removed).

### One-time setup

1. Create a Gmail account for the bot. Turn on 2-step verification, then create an app password
   (Google Account > Security > App passwords).
2. In this repo: Settings > Secrets and variables > Actions > New repository secret. Add
   `GMAIL_ADDRESS` (the bot's address) and `GMAIL_APP_PASSWORD` (the app password).
3. Create accounts on Rightmove, Zoopla, OnTheMarket and OpenRent with the bot address. Make one
   saved search each: 4+ beds, £3,000 to £5,000 pcm, to rent, "instant" email alerts.
   `python scripts/search_area.py` prints the Rightmove, Zoopla and OnTheMarket links for the drawn
   area (saved as "SW London house v6" on Rightmove, "London (Drawn area)" on OnTheMarket and "Putney"
   on Zoopla (alert 33708847), which names drawn searches after the `q` place; redrawn 11 Nov to add
   Earls Court and drop everything south of Earlsfield bar Tooting and Balham, and 13 Dec to take in all
   of Tooting, out to Wandsworth borough's edge, and 15 Dec for the SW12 streets off King's Avenue, east of Clapham South). `stations.py` rules out
   any home placed south of that line (`search_area.south_out`), whichever alert or sweep found it. Save Zoopla's alert
   from its list view: the map view says "0 results" for the shape though the search works. OpenRent can't draw and only
   emails daily: it has four alerts, 5 km round Wandsworth and 3 km each round Hammersmith,
   Tooting and Chiswick (23 Dec: Tooting replaced Wimbledon, Chiswick added).
4. Gmail settings > Accounts > Grant access to your account: add each housemate as a delegate.

## Run locally

```sh
python -m http.server 8000
```

Then open http://localhost:8000.

## Statuses

Each card is a photo frame of one size and four fixed lines (street and rent; icon facts and rent each; station
walk and labels; adverts and when it was added), so every card is the same height and nothing wraps. On a phone
the photo is on top with the labels on its corner. A rent that has changed shows the first rent crossed out beside
today's; pressing it opens each site's price steps under the card. Adverts that are down aren't listed on the card.

The List | Map switch beside the search box shows the same homes (same tab, filters and search) on a map
(`map.js`): a pin per home, coloured like the rent each on the cards, with the number once zoomed in. The "Pins show"
chips swap the number for the minutes to one of the four workplaces, and a key in the map's corner says what the
colours mean. Tapping a pin shows the home's card under the map; in the list, a card's station line opens the map
on that home. The background is CARTO's (free key in `map.js`); `?bg=grey|osm|smooth|transport` (some with `&key=`) tries another.

Map speed: the pins, stations and station names are painted on one canvas, not made as an element each (which
froze phones while pinching). `python tests/map_speed.py [Active|All]` drags, pinches and taps the map in a
phone-sized Chrome with the processor slowed four times and prints how long the frames took; run it before and
after changing `map.js`. On 7 Dec the time the page was frozen during two pinches went from 0.5 s to 0.2–0.35 s
on Active (98 homes) and from 5.2 s to 0.6 s on All (653), with no frozen time left while dragging.

The site doesn't change the listings data. The scripts set `status`: `new` (live, no tag), `no` (ruled out: out of area or
no sharers; shows "Ruled out", hidden from Active) and `gone` (let or taken down; "Gone / let").
A `no` the scripts set records why in `ruled_out`, so a later sweep can undo it (rent cut into range,
say); a `no` set by hand has no `ruled_out` and sticks. Homes with `sharers: "no"` are hidden from
Active whatever their status (the In budget tab went on 2 Dec: the rent dropdown does that). Cards show a photo, the time a home was added, the move-in
date when the advert gives one, the furnishing, and price history; notes stay in the data but aren't shown.
A home with a size (`sqft`) shows it among the facts ("1,437 sq ft") and, beside the rent each, the rent for each
square foot a month ("£2.61/sq ft": lower is more home for the money). The sort box has "Lowest £/sq ft" and
"Biggest first"; homes with no size come last in both and say "No size" in grey.
The search box looks through the street line, the area, the nearest station, the postcode district and that
district's usual name (`DISTRICT` in `app.js`: "tooting" finds a home titled only "Glasford Street, London, SW17");
and the neighbourhoods the home's map position falls in (`PLACES`: rough overlapping circles, so "balham" finds
Mayford Road, whose advert names no area);
every word typed must match the start of a word, in any order.
Every card has a "Google Maps" link (`googleMaps` in `app.js`: a button beside Comment on a wide screen, the end of
the "Open on" line on a phone) that opens Google Maps at the advert's map pin, or looks the street up when the home
has no position. On phones the units read "ft²" and furnishing is shortened
("Part furn."); furnishing is the last fact and the one that is cut with "..." when a line is full.
A filter row under the tabs narrows every tab: a rent slider (the most we'd pay a month, £3,000 to £5,000 in £50 steps; far right is any rent) and furnishing chips (Furnished, Part furnished, Unfurnished, Unknown). Pick
any number of chips; none means all. A first visit starts with Furnished, Part furnished and Unknown picked.
Each chip shows how many homes it would add on the current tab; the tab shows how many are left. `either` homes
count as both furnished and unfurnished; homes whose adverts don't say are Unknown. The ✕ button resets the row, and
the choices are remembered in the browser. The tab isn't: every visit opens on Active.
Standouts leave out homes with an `off_market` warning (an advert let agreed while another site is live).
The scripts still respect `shortlist`, `viewing` and `applied` if one is set by hand, but the site
no longer has tabs or tags for them.

## Likes and comments

Every card ends in a row of three labelled buttons: **Like**, **Not for me** and **Comment**. Like and
Not for me are one vote a person a home (pressing the other switches it, pressing yours again takes it back) and
show how many of us pressed them. Comment opens the home's comments under the card (one card at a time): who
likes it, who doesn't, who hasn't voted, every comment in order, and a box to write one. Anyone can comment or
reply, vote or no vote, as often as they like, and delete their own. After a Not for me the usual reasons are
offered as one-tap comments. Who pressed what and the latest comment are also on the card itself (in the button
row on a wide screen, along the photo's bottom edge on a phone); pressing that opens the comments too. Every
card stays the same height.

Nothing here hides a home. The Wishlist tab is every home with a like: homes still to let first, then most
likes first (the rent and furnishing filters and the sort box don't apply there). Deleting a comment shows an
Undo for a few seconds. On a touch screen the comment box doesn't take the keyboard until it is tapped. There
was a "Remove from the list" for everyone from 15 to 20 Dec; nobody used it and Seb had it taken out (the
database rules still accept `/removed`, and the page ignores it).

**Who you are.** The four names are fixed (`US` in `app.js`: Jamie, Luca, Seb, Thomas). The first press asks
"Who are you?" with four buttons and nothing to type; the name is kept in the browser (`fgoh-who`) and shown in
a button at the top right of the page, which changes it. (Until 20 Dec the name was typed or picked from names
already used, and changed from a link at the very foot of the page: Jamie picked "Seb" by accident and Seb typed
a comment in as a name.)

None of this is in the repo. It lives in a Firebase Realtime Database, project `four-guys-one-house`
(Belgium), owned by the bot Google account: https://console.firebase.google.com/project/four-guys-one-house/database
The page reads and writes it directly with no sign-in (`DB` in `app.js`), and hears other people's changes
within a second. Anyone who has the site's address could write to it: Seb chose to leave it open (15 Dec), it
only holds names, votes and comments.

```
/v1/picks/<home id>/vote/<name>   { "up": true (like) or false (not for me), "text": "", "at": ms }
/v1/picks/<home id>/said/<key>    { "by": name, "text": comment (1-300 characters), "at": ms }   key: "<ms>-<6 letters>"
```

The database's rules (Realtime Database > Rules in the console) allow exactly those writes and nothing else,
and only with one of the four names: adding or renaming a person means changing `US` and the rules. A vote's
`text` is where comments lived before 20 Dec (one a person, only with a vote); the page still shows any it finds
and moves it to `said` when that vote changes.
A vote or comment saved under a home that was later merged into another follows its advert to the surviving home
(`index()` in `app.js`). To read everything:
`curl https://four-guys-one-house-default-rtdb.europe-west1.firebasedatabase.app/v1.json`. The scripts don't
read it. `python tests/wishlist.py` runs the whole flow in phone- and desktop-sized Chrome against a fake
database.

## Listing fields

`id`, `title`, `area`, `rent` (monthly £), `beds`, `baths`, `available`, `sharers` (`ok` / `unknown` / `no`),
`status`, `url` (main link), `links` (every known source), `source` (`import` / `search` / `manual`),
`added` (YYYY-MM-DD), `added_at` (UTC time it reached the list, `2026-10-31T14:55Z`; homes before 26 Oct
have none), `photo` (advert image URL), `ruled_out` (why the scripts set `no`),
`checked`, `notes` (list of strings), `prices` (list of `[date, rent, site]`),
`loc` (`[lat, lon]` of the street, from `stations.py`), `commute` (minutes to each workplace, keyed by
`data/workplaces.json` ids), `station` (`{name, kind, walk}` minutes; the street is looked up with the postcode district from the
title or an advert link), `off_market` (`{why, checked}`, set by `check_live.py`; one that only says
"ChatGPT sweep says ..." is undone by a later sweep saying live), `down` (links found let or taken down
while the home is still live, set by `check_live.py`),
`not_same` (ids of homes that look alike but aren't; `dedupe.py` never merges them),
`furnished` (`furnished` / `part` / `unfurnished` / `either` when the landlord will do both; missing when no
advert says), `sqft` (floor area in square feet, from the floorplan or the advert, see `floor_size.py`; missing
when neither says), `no_size` (set by hand, with the reason, on a home whose adverts give a size that isn't its
own: `check_live.py` then leaves `sqft` off), `sweep_live` (the last day a sweep found a held home live) and `recheck` (why the sweep should
open it again; both set by the scripts).
