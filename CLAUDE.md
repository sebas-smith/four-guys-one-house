# Four Guys One House: notes for Claude

Read README.md first: it explains the search, the data and every script and workflow.

## Where things stand (27 Oct 2026)

- Site live: https://sebas-smith.github.io/four-guys-one-house/ (always opens on the Active tab, Seb 5 Dec).
- ChatGPT scheduled task "SW London house sweep" runs daily 18:00 Europe/London and commits
  `sweeps/YYYY-MM-DD.csv` through its GitHub connector. It also checks the previous sweep merged.
  Since 18 Oct its instructions say to open each advert and only call it live with no "Let agreed"/
  "Under offer" label, else "unverified" (merged as To review). `check_live.py` still double-checks.
- Bot Gmail 4guysonehouse@gmail.com is set up (repo secrets `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`);
  `alerts.yml` reads it about every 10 minutes (see 5 Dec). Its password
  was reset on 25 Oct, so the app password was remade the same day; if the Google password
  changes again, the app password dies and the Action logs "skipping" or fails at login.
  Seb is signed in to the bot Gmail in Chrome as the second account (`mail.google.com/mail/u/1/`).
- Portal alerts set up 25 Oct on all four portals, signed in as the bot in Chrome
  (see README "One-time setup" and `scripts/search_area.py`). On 26 Oct the area grew to take in
  Clapham (SW4), Shepherd's Bush (W12) and Chiswick (W4): new Rightmove ("SW London house v2") and
  OnTheMarket and Zoopla alerts replaced the old ones, OpenRent got a third alert (Hammersmith 3 km)
  and the ChatGPT task's scope sentence was updated. Zoopla sign-in needs an emailed code that Seb
  types; Chrome was signed in to it on 26 Oct.
- ChatGPT task instructions rewritten 25 Oct (read them in ChatGPT > Scheduled > SW London house
  sweep > ... > Edit). Now: agent websites first,
  daily rechecks only of homes with no Rightmove/OnTheMarket/Marsh & Parsons link, a short portal
  backstop, Marsh & Parsons-only homes reported "unverified", "removed" only when every advert is down.
- Marsh & Parsons leaves let adverts up unlabelled; `check_live.py` asks its API instead.
  `check_live.py` sets `checked` whenever it reads an advert.
- 27 Oct: real alerts from all four portals arrive and parse; samples are in `tests/emails/`.
  A full review fixed newsletters failing the Action, Zoopla price-cut and OpenRent parsing,
  W postcodes and West London stations, Foxtons let detection, sweep catch-up, 11 duplicates
  and the site's "was £X" and Standouts rules.

- 29 Oct check: all Actions and sweeps healthy. Ivy Crescent W4 (4 entries, one house by photos) merged into
  `marshandparsons-VBR2535277`; `onthemarket-19773630` (saved as Chartfield Avenue by the pre-fix parser,
  really Yelverton Road) folded into `rightmove-174678032`. Sample `tests/emails/onthemarket_in_your_area.eml`
  covers OnTheMarket's details-before-link layout.

- 31 Oct audit (four agents: data, coverage, pipeline, site). Fixed: OnTheMarket leaves withdrawn
  adverts up as `"status":"retracted"` (16 "live" homes were let or gone); emailed price cuts ignored
  when the portal had no earlier price; relists made duplicates; Marsh & Parsons £5,000 read as
  £5,001; Foxtons one-day false "taken down"; Dexters never read. Area grown to north Battersea, all
  of W4 and East Acton/Old Oak (W3, W10/W11 excluded); new alerts on all three drawing portals and the
  ChatGPT scope sentence updated; 31 homes already on the market backfilled from a Rightmove search.
  Site now shows a photo and the time added; notes, the New tag and "Availability unknown" removed
  at Seb's request.

- 31 Oct: four full redesign mock-ups in `designs/a`–`d` (editorial, map, swipe deck, data desk), linked from
  `designs/index.html`, all reading the live data. Waiting for Seb to pick one; the root site is unchanged
  until then. When one is chosen, move it to the root and point its fetches back to `data/`.
- 31 Oct: `designs/map` is a standalone map module (`FGOHMap.mount`, how-to at the top of `map-view.js`) to add
  to whichever design is picked: pins from `loc`, lines from `data/lines.json`, commute times (`commute`) to the
  four workplaces in `data/workplaces.json` (LCP, Tritax, Q5 by TfL; Wentworth by car).

- 3 Nov audit (`dedf406`, `34501ad`): 13 more duplicates merged by photos (Faraday Road and Merton Road
  are different houses); relists join the existing home once one of its adverts is down; Hamptons matched
  on P-reference; dead main links recorded and skipped for "Open on"; `check_live.py` reads the rent on live
  Rightmove/OnTheMarket adverts and corrects it; Zoopla emails keyed on ID plus subject; postcodes also
  checked in advert links. SW9, SW1V and homes under £3,000 stay in, as Seb chose. Squarey Street is 4 bed
  (floorplan), despite "3 bedroom" headlines.
- 4 Nov: rent changes under £5 are weekly-conversion jitter and ignored everywhere (`JITTER = 4` /
  `same_price` in `ingest_alerts.py`; a £5 change is a real cut); 3 jitter changes reverted. Ruled-out homes
  no longer count in check_live's "newly off the market". Merged Colebrook Close, Divis Way, Flanders
  Crescent, Rowditch Lane (£3,800); OpenRent 3086477 linked to `rightmove-94709247` (Percy Road); `not_same`
  set on Faraday Road and Merton Road pairs. Zoopla saved search "Putney" recreated (id 33554557) excluding
  house shares, student and retirement homes. OpenRent: Chrome is signed out of the bot and it needs the
  password typed, so its three alerts are unchecked until Seb signs in.
- 10 Nov: "one new home a day" was the Standouts tab, not the pipeline (about 5 homes a day arrive). At Seb's
  request Standouts no longer need 2+ baths and allow a 10-minute walk. New `photo_dupes.py` (alerts and sweep
  workflows) merges same-house adverts by photo hash and records non-matches in `not_same`: 12 merged on the first
  runs. `stations.py` takes positions from the advert's map pin first. `check_live.py` no longer marks a home gone
  while unread adverts (Zoopla/OpenRent/agents) remain: it holds it up to 5 days and lists it in `data/recheck.json`
  for the ChatGPT sweep. A local recheck of 164 gone homes brought back 5 (Wadham Road, Cranford Close, Hubert
  Grove, Alderbrook Road, and Strathearn Road with a let warning).
  Alert emails' listing photos are now saved (`photos_seen`) so photo_dupes can match Zoopla/OpenRent-only adverts
  on GitHub. The ChatGPT task's Step 2 now also rechecks `data/recheck.json`. Barons Court/West Kensington (W14)
  were already inside the drawn area.
- 11 Nov: area redrawn at Seb's request: Earls Court/West Brompton added (to Warwick Road and Cromwell Road;
  not Gloucester Road), and nothing south of Earlsfield except Tooting and Balham (Wimbledon, Wimbledon Park,
  Raynes Park, Colliers Wood, Haydons Road out). New alerts: Rightmove "SW London house v4", OnTheMarket
  "London (Drawn area)", Zoopla "Putney" 33584152; old ones deleted. ChatGPT scope sentence updated.
  `stations.py` rules out homes south of the line (`search_area.south_out`): 39 on the first run.
  OpenRent's 3 km Wimbledon alert still runs (Chrome is signed out of OpenRent); its southern homes get
  ruled out automatically. Held homes that are already ruled out are no longer sent to ChatGPT to recheck.
- 2 Dec check: all three workflows and the daily sweep healthy since 11 Nov (one failed run, 27 Nov). Fixed:
  scheduled runs checked out the commit they were queued on, so one queued behind another clashed on push
  (now `ref: main`); crons moved off :00/:15 (alert runs had thinned to one a day); N/NW/E postcodes excluded
  (two Tottenham adverts pinned in W12); homes live only on Zoopla/OpenRent got "not checked yet" every
  morning (now `sweep_live`/`recheck`, see README). New `furnished` field; the site got a filter row (rent dropdown, multi-select furnishing chips);
  the ChatGPT task's CSV has a `furnished` column for homes GitHub can't read.
- 2 Dec (later): "Putney SW15" showed three times: one OpenRent flat also on Zoopla and OnTheMarket, with no
  street and no position GitHub could read, so it was never compared. `photo_dupes.py` now also pairs such
  vague adverts (`vague_twin`), and a bug is fixed where the email-photo fallback compared a home with its own
  gallery (always "same"). All 29 photo merges on live homes were re-checked against the real galleries from
  Seb's PC: 28 confirmed; Somerset Road W4's OpenRent advert (one photo, same street and £4,650) can't be proved
  either way and stays merged. Running `stations.py` and `photo_dupes.py` locally settles what GitHub can't read.
- 5 Dec check: Rightmove and OnTheMarket area searches (121 live adverts each) compared with the list: one home
  missing, listed that day. GitHub was running the 15-minute alerts schedule only two or three times a day, so
  `alerts.yml` now chains itself: its `again` job sleeps 10 minutes and dispatches the next run, only if no newer
  run exists. The cron stays as a restart. `listings` concurrency moved to the `ingest` job for that. Agent websites
  and photo_dupes' retries still run only once every 3 hours (a cache entry per 3-hour slot marks them done), or
  when a run brings something new, at Seb's request: the 10-minute runs otherwise only read the Gmail inbox.
- 5 Dec (later): "Putney SW15" was still there three times: Colebrook Close listed by three agents, each with
  its own photos, so `photo_dupes.py` had marked them different. Now a tight twin (same street, beds, rent
  within £50; or no street and pins within 60 m) merges whatever the photos, and same-street pairs are never
  marked different (`tight_twin`; keep two apart by hand with `not_same`). `gallery()` read no .png photos and,
  on a removed OnTheMarket advert, other homes' photos: fixed, OnTheMarket hashes re-read. Merged by eye:
  Colebrook Close x3, Smeaton Road x3, Lexton Gardens, Arcadian Place. Deeside Road (£3,300/£3,400) and
  Somerset Road (£4,900/£4,650) pairs are unproven and stay apart.
- 5 Dec: `check_live.py` reads the move-in date off live adverts (`available`: a date or "Now"; `stations.py`
  does it for new homes) and falls back to the advert's tags and description for furnishing when the portal
  field is empty or "Ask agent". The site shows "Available now" / "Available 26 Jan".
- 5 Dec: `designs/cards` shows three card layouts (fact grid, table, price first) beside the current card, on live
  data, because the cards had become hard to read. Seb preferred the current card with "a tiny bit more
  separation": the facts line is now in the text colour with a hairline between facts (never at the start of a
  wrapped line), tags sit on their own line under it and "Added" is at the card's foot. `designs/cards` is kept
  for reference only.
- 5 Dec (evening): Seb asked for icons on the card's facts and for photos to always appear. `app.js` `fact()`/`ICON`
  draw an icon and a value per fact (pin, bed, bath, sofa, calendar, train). Photos: 168 saved `http://`
  OnTheMarket addresses were being dropped by the site (now https, and saved as https from here on); the card tries
  a larger size, then the saved one, then the email photos; `stations.py` saves a new home's photo on arrival;
  `check_live.photo()` reads Rightmove .png and only the advert's own photo. Two Chestertons-only homes have none
  (their site returns 403).
- 5 Dec (night): Seb asked for everything aligned, Standout on the right and every card the same size. `card()` now
  builds four fixed lines beside a photo frame of one size (street | rent; facts | rent each; station | labels;
  adverts | added). Nothing wraps: long text is cut with "..." (full text in the tooltip, `shortAddress` trims
  "London" and a repeated postcode district), other adverts beyond two sit behind "+N", a changed rent shows the first rent
  crossed out beside today's and pressing it opens the steps (Seb chose this from `designs/price`), a home with no photo gets a house outline. On phones (640px and
  under) the photo is on top, the labels sit on its top right corner and there are five lines. Measured: all 60
  cards on a page are the same height at 1084, 390 and 360px wide. Tabs are four equal boxes on phones
  ("Everything" is now "All"); the sort box is beside the search box.
- 5 Dec (late): the main site has a map view (Seb: simple and easy to use). A List | Map switch beside the search
  box (`#map` in the address opens it); `map.js` (`HouseMap.show`) draws the homes the current tab and filters
  give: a dot per home, the rent each once zoomed in, or minutes to a workplace from the "Pins show" chips (the
  choice is remembered). A key in the corner explains the colours. Tapping a pin puts the normal card under the
  map (on phones the map stays pinned at the top); a card's station line in the list opens the map on that home.
  Lines and stations are drawn only in and just around the area. Leaflet loads only when the map is first opened. Background: CARTO, with Seb's free key in
  `map.js` `KEYS` (6 Dec; CARTO prints "API key required" without one); `?bg=grey|osm|smooth|transport` (+`&key=`)
  tries others, and Esri grey is the keyless fallback. `designs/map` and
  `designs/b` are the older mock-ups, kept for reference.
- 6 Dec: map background is CARTO (key above). Seb tried plain pins and went back to price colours; the Standout
  ring on pins is gone at his request. Grouping close pins under a count was tried twice the same day and
  dropped: every home keeps its own pin (homes on one exact spot are fanned out, `stacks()` in `map.js`). The filter
  row is a grid on wide screens so the clear button never drops to its own row (the slider gives up room).
- 6 Dec: `commutes.py` also saves `commute_cycle` (minutes cycling all the way) and `commute_lime` (hire bike to
  a station and on: `[minutes, station, minutes on the bike, what you take]`), both from TfL's planner, kept
  separate at Seb's request. On the map, a workplace chip brings a second row "Going by": Public transport | Lime
  to station | Cycle (remembered); the picked home's card has all the times per workplace under it. Wentworth is
  still a no-traffic drive (OSRM); rush-hour times need a traffic router with a key (TomTom is free).
- 6 Dec (night): workplace labels on the map are buttons (tap for the minutes to it, again for rent each). TfL
  key: repo secret `TFL_APP_KEY` (Seb's, free), used by `commutes.py`. It does not lift the journey planner's
  per-address limit: more than about two requests at a time gets a 429 for minutes (the script waits as told).
  A "Lime to station" journey only counts with a ride of 20 minutes or less and a train or Tube after it.
- 6 Dec (night): Wentworth also has a drive time in traffic (`commute_traffic`, TomTom's historic traffic,
  arriving 09:00 on a Wednesday; set `"arrive": "07:30"` on the workplace in `data/workplaces.json` to change it,
  then `python scripts/commutes.py --all`). Repo secret `TOMTOM_KEY` (Seb's, free). The map's Wentworth pins show
  the traffic time; the card's list shows both.
- 6 Dec (night): Seb found the map laggy on his phone. `map.js` no longer rebuilds every pin on each zoom and tap
  (`restyle()` changes only what changed), joins the rail track's thousands of short pieces before drawing, draws
  stations on a canvas and adds them and their names only once zoomed in, and phones get no pin shadows.
  Not measured on a real phone. The "?" on some Lime-to-station pins is left as it is (Seb: don't fix).
- 7 Dec: two things. (1) `alerts.yml` had failed since late morning: every 10-minute run downloaded the whole
  week's emails and Gmail slowed its IMAP to a crawl (36 s on 4 Dec, 5 minutes then timeouts on 7 Dec; the
  chain also stopped at 19:23). `ingest_alerts.py` now asks for the headers only and downloads an email only if
  it hasn't been read: 31 s again, backlog read (1 new home). (2) Seb still found the map laggy on his phone.
  Measured this time (`tests/map_speed.py`: phone-sized Chrome, processor slowed 4x): Leaflet moved every pin
  and station-name element on each pinch frame. Pins, stations and names are now painted on one canvas
  (`paint` in `map.js`; faces cached in `sprite`; taps matched by position in `hit`; `glide` moves the pins
  through Leaflet's zoom animation). Looks the same; pins can no longer be reached with the keyboard (the list
  can). Numbers in README "Map speed". Still not tried on a real phone.
- 7 Dec (later): Seb saw the pins flash on his phone at the end of every drag. Not reproducible on the PC; the
  likely cause was moving and repainting the one canvas in the same instant. `map.js` now has two canvases:
  after a drag the hidden one is painted in the new place and they change over a frame later (`settle`).
  Seb also asked whether there is a better way to do maps: yes, MapLibre GL JS (the whole map drawn by the
  graphics chip). Offered as the next step if the phone is still not smooth; not started.
- 13 Dec: the map still flashed after every move, on phone and PC. Cause found: inside `build()` in `map.js` a
  function that loads the background tiles was also named `paint`, hiding the pin painter, so every `moveend` and
  `zoomend` threw the whole background away and loaded it again (the pins were never the problem; the 7 Dec
  two-canvas change was aimed at the wrong thing but is harmless). Renamed to `background`. `tests/map_flash.py`
  watches every frame of drags and zooms (desktop and phone sizes) and fails if the background reloads or the pin
  canvas is missing or empty: 10 of 10 failed before, 0 after. MapLibre was not needed.
- 13 Dec (later): two requests from Seb. (1) The map is wider than the page's column on screens of 800px and
  up (`.mapframe` in `style.css`: up to 1500px, 24px from each edge, 72vh tall); chips and card stay in the column.
  (2) "Cover all of Tooting": the drawn area (`search_area.py` POINTS, `map.js` AREA) now follows Wandsworth
  borough's edge round Tooting (from OpenStreetMap's boundary): Summerstown and St George's west to the Wandle,
  Furzedown in the east. Colliers Wood and Mitcham (CR4) stay out; `south_out` now uses the shape itself.
  SW16 postcodes are still excluded by `excluded()`, so Furzedown's SW16 streets do not come in (ask Seb).
  New alerts: Rightmove "SW London house v5" (v4 removed), Zoopla "Putney" 33699984 (33584152 deleted).
  OnTheMarket: Chrome was signed out, so its alert is still the 11 Nov shape until Seb signs in; then open the
  OnTheMarket link from `python scripts/search_area.py`, Create alert, and delete the old one. A Rightmove
  search of the new area (127 adverts) against the list: 8 adverts linked to homes already listed, Pevensey
  Road (was ruled out as south) and Cobbold Road brought back as relists, no home missing altogether.
- 15 Dec: Seb asked for a wishlist and a way to deal with homes people have issues with (reversing the
  read-only choice of 27 Oct). After trying a first version the same day he chose: a heart or a thumbs-down
  each (one vote a person a home) with an optional comment; votes never hide a home; a separate "Remove from the
  list" that asks first, after which the home shows only under All with "Put back" (votes and comments kept);
  counts on the buttons and first names on the card; every card the same height (details open in a panel on a
  press). Storage: a Firebase Realtime Database under the bot Google account (project `four-guys-one-house`,
  Belgium, no sign-in). Seb was offered a secret link to close it to outsiders and said leave it open. All in
  `app.js`; see README "Hearts, thumbs-down and Remove". The rules are edited in the Firebase console (Realtime
  Database > Rules), signed in as the bot in Chrome (`console.firebase.google.com/u/1/`); the editor closes
  brackets by itself, so type the rules on one line and delete what is left after the cursor.
  `tests/wishlist.py` checks it all against a fake database: run it after touching the cards.
- 15 Dec (later): area grown a little east of Clapham South at Seb's request, to take in the SW12 streets off King's
  Avenue (Copthorne Avenue, Parkthorne Road, Lexton Gardens, Thornton Gardens): `search_area.py` POINTS, `map.js` AREA.
  `excluded()` no longer drops "Streatham Hill" when the advert says SW12. New alerts: Rightmove "SW London house v6",
  Zoopla "Putney" 33708847; the old ones are deleted. ChatGPT scope sentence updated.
  OnTheMarket's
  alert was made new too (Seb signed in). `zoopla-74575023` was listed as Alderbrook Road: now
  Copthorne Avenue, with its second Rightmove advert 95110635 linked. It is the advert found on 15 Dec to use another
  house's photos and floorplan (Wanstead Road, Bromley).
- 19 Dec: Seb asked whether homes on agents' own websites are being missed. Measured: about 45 agents' sites
  read and compared with the list; of about 50 fitting homes live on them, one was missing (Roehampton Lane,
  James Anderson, on no portal). The bigger fault was the other way: five homes shown live that their agent
  had as let or under offer. So `agent_feeds.py` now reads seven more agents' whole lists (Winkworth, Foxtons,
  KFH, Dexters, Savills, Douglas & Gordon, James Anderson), and an agent's own word that a home is taken takes
  it off the list (see README; `data/agent_status.json`, `own` in `check_live.py`). Chestertons, Hamptons,
  John D Wood and Jacksons can't be read by script: Chestertons, Hamptons and John D Wood load in Seb's Chrome
  (Chestertons: `/api/properties?params=...` from a page on the site), and what is read there is written into
  `data/agent_status.json` by hand; it counts for 30 days, so reread them when asked. Jacksons blocks Chrome too
  (its platform's own address, `jacksonsestateagents.homeflow.co.uk`, skips the check: not used, it is getting
  round their bot protection). Crabtree Lane SW6 was on Rightmove but never emailed: listed 15 Dec, the day the
  alert was replaced; added by hand. Not decided: Crusoe Road, Mitcham CR4 is on the list (its pin is inside the
  drawn shape; `excluded()` has no CR4); Kersfield Road £5,000 is gone from Douglas & Gordon's own site but
  still on Rightmove.
- GPT-6.3 Astra (Seb's ChatGPT Plus) reviews code changes before they go live: `codex exec -m gpt-6.3-astra`,
  see the global CLAUDE.md. Its first review of the agent readers found seven real faults.
- 19 Dec (night): Seb asked how intuitive the hearts and comments are and for options in an artifact; he said
  "remember this for another time", so nothing is built: pick it up from here. The options are on a private
  design canvas: https://claude.ai/artifact/SkBhFFggXXarHTiG6PsiDW ("Hearts and comments: options": today's card
  with four numbered problems, then A, B, C as phone mock-ups; the generator is not kept, redraw from the canvas).
  Found on the live site and in the database: 12 votes on 11 homes in four days (Seb 5 hearts and 1 thumbs-down,
  Jamie 6 hearts), 5 comments, all Seb's, 0 removals, and the other two housemates have not voted. Problems:
  (1) two small unlabelled icons on the photo (30px on a PC, 38px on a phone) that vote on the first press;
  (2) a comment is hidden behind the small line of names; (3) nobody can comment or reply without voting first,
  so Seb's "Maybe busy main road?" can't be answered; (4) the red "Remove from the list" is the loudest thing in
  the panel; also nothing tells anyone when a hearted home is let (Oxford Road and Arcadian Place went on 19 Dec),
  and 5 of Jamie's 6 hearts have had no response from Seb. Options: A (recommended first, smallest) labelled
  Like / Not for me buttons under the facts, a "who likes it, N comments" line, comment or reply without voting,
  Remove inside a three-dot menu, at the cost of one more line per card; B four circles per home (liked, not for
  me, not voted yet), the wishlist grouped by how many agree, and a banner "Jamie likes 5 homes you haven't
  voted on"; C a "Since you last looked" list (who liked what, liked homes now let) and a real thread per home.
  Seb has not chosen. A comment-only entry needs a new shape in the database (today a comment lives on a vote).
- 20 Dec: Jamie picked "Seb" by accident in "Who are you?" on his phone and Seb had typed a comment in as a
  name, so Seb asked for it fixed and the wishlist made better; he chose a fixed list of names and "I guess A"
  from the canvas above. Built: the four names are fixed (`US` in `app.js`: Jamie, Luca, Seb, Thomas), picked
  from four buttons with nothing to type, kept under a new key (`fgoh-who`, so every device is asked once
  more) and shown in a button at the top right of the page that changes it. Option A: a row of labelled
  buttons at the foot of every card (Like, Not for me, Comment), comments are a
  thread anyone can write to without voting (`/v1/picks/<id>/said/<key>`), and the latest comment shows on the
  card. The database rules were changed in the console to allow `said` and only the four names (`people` is
  gone); the three comments that lived on votes were moved over. See README "Likes and comments".
  "Remove from the list" is gone altogether: Seb asked whether it was useful (0 uses in five days) and said drop it.
  A UI review and a code review by Claude subagents found 11 and 5 real faults, all fixed (keyboard popping up on
  phones, cut-off names, no Undo, a failed send losing the text). The GPT review hung and used up the ChatGPT
  limit until 18:44, so the 18:00 sweep of 20 Dec may have failed: check it.
  Left alone at Seb's word: three likes saved as "Seb" on 20 Dec at 14:44 and 15:00 (St John's Hill, Undine
  Street, Selkirk Road) that may be Jamie's. B (four faces, wishlist by agreement, nudges) and C
  ("since you last looked") are not built.
- 23 Dec: Seb asked for the floor size and the rent per square foot on the cards, "for all active and all future".
  New `scripts/floor_size.py` (`sqft` on a home): the floorplan image first, read with OCR (`rapidocr-onnxruntime`)
  and believed only when its sq ft and sq m figures agree, else the advert's own size box (agents type that in:
  of 32 homes with both, 12 boxes were off). `check_live.py` reads it every morning and `stations.py` for a new home
  as it arrives; each plan is read once (`data/floorplans.json`). 84 of the 133 homes on the Active tab have a size; the rest have
  no plan and no box. The card shows "1,437 sq ft" among the facts (order now beds, baths, size, move-in,
  furnishing; furnishing is the one cut with "..." on a full line) and "£2.61/sq ft" beside the rent each; the sort
  box has "Lowest £/sq ft" and "Biggest first". On phones: "ft²" and "Part furn.". Cards measured the same height at
  1084, 780, 730, 390 and 360px. `no_size` (by hand, with the reason) keeps a size off a home: set on Copthorne
  Avenue, whose advert uses another house's floorplan. Asked what else would be as useful, Claude suggested the
  smallest bedroom's size and whether there is a separate living room (both on the floorplan the OCR already
  reads), then the EPC rating (on about two thirds of adverts); council tax band is on only a fifth. Not built: Seb said the fourth bedroom is easy to see in the photos.
  Later the same day Seb found a card with no size "annoying" and that searching "tooting" missed Glasford Street
  (titled only "London, SW17"): a home with no size now says "No size" in grey, and the search also looks at the
  station, the postcode district and its name (`DISTRICT`) and the neighbourhood the map position is in (`PLACES`), any word order.
  Seb also asked for an "open in Google Maps" button: every card has one (`googleMaps`; beside Comment on a wide
  screen, at the end of the "Open on" line on a phone), opening the advert's map pin.
  A Claude subagent reviewed the change (nine small points, the real ones fixed).
- 23 Dec (later): Seb signed in to OpenRent in Chrome. Its three alerts were all running; measured against the
  drawn area, the Wimbledon circle covered almost none of it and west Chiswick and Furzedown were outside every
  circle, so (Seb agreed) the Wimbledon alert is deleted and two are new: 3 km round Tooting and 3 km round
  Chiswick, beside Wandsworth 5 km and Hammersmith 3 km. No in-area home in the new circles was missing from the list.
  The two Glasford Street SW17 adverts (KFH £4,350, the landlord's own on OpenRent £4,000) are one flat by their
  photos: merged into `rightmove-95970105`, shown at £4,000. Its landlord says the four-sharer licence is still awaited.
- 23 Dec (evening): Seb found Oakhill Court (Foxtons) and "Upper Richmond Road" (Dexters) on the list as two homes:
  "has to stop happening". One flat, but two photo shoots, two floorplan drawings, two street names and pins 720 m
  apart, so `photo_dupes.py` never compared them. Now every live pair with the same beds, rent within 8% and pins
  within 1 km is compared, and merged when the rooms on their floorplans measure the same and two different agents
  have it, or when their rents were changed on the same two or more days (`fact_twin`; rents within £50 either way).
  `floor_size.py` keeps each plan's rooms and each advert's agent in `data/rooms.json`, and now reads see-through
  PNG plans (they were read as black). The first version merged Ibsley Gardens with Alton Road (two Foxtons
  maisonettes on one estate, same layout): hence "two different agents". A Claude subagent's review found four real
  faults, all fixed. Merged by eye the same evening: Oakhill Court, Lexton Gardens (Keating £4,299 / Foxtons £4,500),
  Valnay Street (Foxtons £4,200 / landlord on OpenRent £4,000), Barrowgate Road (Dexters as a third agent), Kersfield
  Road (Douglas & Gordon's £5,000 advert is the £3,500 maisonette again). Still not automatic: one home with two
  agents at rents more than £50 apart (they show under "couldn't tell" in the run's log when on one street).
  Several Foxtons adverts on the list are SHORT LET versions at a higher rent of homes also listed as long lets.
- `AGENTS.md` is a Codex copy of this file ("Claude" -> "Codex"); regenerate it when this file changes.

## The site has to be good (Seb, 2 Dec)

The housemates use the site every day, so design each control properly the first time rather than shipping
the quickest thing and waiting to be corrected. For a filter: use chips you can multi-select when the values
aren't exclusive (furnishing), give "unknown" its own choice instead of folding it into another, show counts,
and leave out filters nobody asked for (the beds and station-walk dropdowns and the In budget tab were removed
the same day). Check it in the browser before saying it's done.

## Next steps

1. Gmail delegation: Seb sends the other three housemates' Gmail addresses; Claude adds them in
   the bot Gmail (Settings > Accounts > Grant access). Seb types the password if Google asks.
   No Google Group: the housemates don't want alert emails.

Done 27 Oct: placeholder homes filled in from their adverts (two were duplicates, now merged);
emailed price changes for adverts already on the list now update the home (`new_price` in
`ingest_alerts.py`). Seb chose a read-only site (until the wishlist of 15 Dec): no status buttons, and the To review /
Shortlist / Viewing labels and tabs were removed.

## Gotchas

- Windows: run Python with `encoding="utf-8"` on every open; heredocs mangle regex backslashes,
  so edit code with the Edit tool.
- Workflows share the `listings` concurrency group so they don't overwrite each other.
- Zoopla rate-limits after a few hundred requests from one IP; blocked fetches count as unknown.
