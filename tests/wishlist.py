"""Who are you?, Like, Not for me, comments and Remove on the site, start to finish, in a phone-sized and a desktop-sized Chrome. The shared
database is faked here (nothing is written to the real one): the page's requests to it are answered from `db`.

    pip install playwright && playwright install chromium
    python tests/wishlist.py [folder for screenshots]

Prints "ok" lines and ends with "all passed", or stops at the first thing that is wrong.
"""
import asyncio, json, pathlib, subprocess, sys
from urllib.parse import unquote, urlparse
from playwright.async_api import async_playwright

REPO = str(pathlib.Path(__file__).resolve().parent.parent)
SHOTS = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
PORT = 8766


def put(db, path, value):
    keys = [k for k in path.split("/") if k]
    trail = [db]
    for k in keys[:-1]:
        trail.append(trail[-1].setdefault(k, {}))
    if value is None:
        trail[-1].pop(keys[-1], None)
        for at, k in reversed(list(zip(trail, keys))):  # like the real one, it keeps nothing empty
            if at.get(k) == {}:
                del at[k]
    else:
        trail[-1][keys[-1]] = value


async def run(p, width, height, phone):
    db, sent = {}, []

    async def answer(route):
        req, path = route.request, unquote(urlparse(route.request.url).path)[len("/v1"):-len(".json")]
        if req.method == "GET" and "event-stream" in (req.headers.get("accept") or ""):
            await route.fulfill(status=200, content_type="text/event-stream", body=f"event: put\ndata: {json.dumps({'path': '/', 'data': db or None})}\n\n")
        elif req.method == "GET":
            await route.fulfill(status=200, content_type="application/json", body=json.dumps(db or None))
        else:
            value = None if req.method == "DELETE" else json.loads(req.post_data)
            put(db, path, value); sent.append((req.method, path, value))
            await route.fulfill(status=200, content_type="application/json", body=json.dumps(value))

    b = await p.chromium.launch(headless=True)
    ctx = await b.new_context(viewport={"width": width, "height": height}, device_scale_factor=2, is_mobile=phone, has_touch=phone)
    page = await ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    await page.route("**/*firebasedatabase.app/**", answer)
    await page.goto(f"http://127.0.0.1:{PORT}/index.html")
    await page.wait_for_selector(".row .act")
    name = f"{width}px"
    count = lambda tab: page.evaluate("(t) => +[...document.querySelectorAll('.tab')].find((b) => b.firstChild.textContent === t).querySelector('.n').textContent", tab)
    def check(what, ok):
        assert ok, f"{name}: {what}"
        print(f"ok  {name}: {what}")

    active = await count("Active")
    same = "new Set([...document.querySelectorAll('.row')].filter((r) => !r.querySelector('.why')).map((r) => r.offsetHeight)).size === 1"
    fits = "[...document.querySelectorAll('.row')].every((r) => { const b = r.querySelector('.bar'); return b.scrollWidth <= b.clientWidth + 1 && r.scrollWidth <= r.clientWidth + 1; })"
    check("no wishlist yet", await count("Wishlist") == 0)
    check("every card is the same height", await page.evaluate(same))
    check("page is not wider than the screen", await page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    check("the row of buttons fits its card", await page.evaluate(fits))
    check("tabs fit their boxes", await page.evaluate("[...document.querySelectorAll('.tab')].every((t) => t.scrollWidth <= t.clientWidth + 1)"))
    check("buttons say what they do", [await page.locator(".row").first.locator(f".act.{k} .word").inner_text() for k in ("up", "down")] == ["Like", "Not for me"])
    if phone:
        check("buttons are big enough to tap", await page.evaluate("[...document.querySelectorAll('.row .act')].every((b) => b.offsetHeight >= 44 && b.offsetWidth >= 44)"))
    ids = await page.evaluate("[...document.querySelectorAll('.row')].slice(0, 3).map((r) => r.dataset.id)")
    row = lambda i: page.locator(f".row[data-id='{ids[i]}']")
    who = ".votes.onpic" if phone else ".votes.inline"
    said = lambda i: sorted(db["picks"][ids[i]].get("said", {}).values(), key=lambda c: c["at"])

    # Like asks who you are once: four names to press, nothing to type. It saves and stays out of the way.
    check("the top of the page asks who you are", await page.locator("#me").inner_text() == "Who are you?")
    await row(0).locator(".act.up").click()
    check("four names, no box to type in", await page.locator("dialog.who .names .chip").all_inner_texts() == ["Jamie", "Luca", "Seb", "Thomas"] and await page.locator("dialog.who input").count() == 0)
    if SHOTS:
        await page.screenshot(path=str(SHOTS / f"who-{width}.png"))
    await page.locator("dialog.who .chip", has_text="Seb").click()
    await page.wait_for_function("(id) => document.querySelector(`.row[data-id='${id}'] .act.up`).getAttribute('aria-pressed') === 'true'", arg=ids[0])
    v = db["picks"][ids[0]]["vote"]["Seb"]
    check("like saved under the name, nothing else written", v["up"] is True and list(db) == ["picks"])
    check("card shows the count and the name", await row(0).locator(".act.up .n").inner_text() == "1" and "Seb" in await row(0).locator(who).inner_text())
    check("a like opens nothing", await page.locator(".why").count() == 0)
    check("wishlist tab counts it", await count("Wishlist") == 1)
    check("name remembered and shown at the top", await page.evaluate("localStorage.getItem('fgoh-who')") == "Seb" and await page.locator("#me").inner_text() == "Seb")
    await page.locator(".toast").first.wait_for()
    check("told how to change the name", "You're Seb" in await page.locator(".toast").first.inner_text())

    # a comment needs no vote
    await row(2).locator(".act.talk").click()
    await row(2).locator(".whytext").fill("Is this on a main road?")
    await row(2).locator(".why .go").click()
    await page.wait_for_function("[...document.querySelectorAll('.sayline')].some((p) => p.textContent.includes('main road'))")
    check("comment saved without a vote", [(c["by"], c["text"]) for c in said(2)] == [("Seb", "Is this on a main road?")] and "vote" not in db["picks"][ids[2]])
    check("the card shows the comment", "Is this on a main road?" in await row(2).locator(who).inner_text() and await row(2).locator(".act.talk .n").inner_text() == "1")
    check("it is not on the wishlist for that", await count("Wishlist") == 1)

    # Not for me on another home opens the comments: a reason is one tap; nothing is hidden by it
    await row(1).locator(".act.down").click()
    await row(1).locator(".why .chips").wait_for()
    check("only one set of comments open at a time", await page.locator(".why").count() == 1)
    check("reasons come before the text box", await page.evaluate("document.querySelector('.why .chips').getBoundingClientRect().top < document.querySelector('.whytext').getBoundingClientRect().top"))
    if SHOTS:
        await row(1).screenshot(path=str(SHOTS / f"panel-{width}.png"))
    await row(1).locator(".why .chip", has_text="Too small").click()
    await page.wait_for_function("[...document.querySelectorAll('.sayline')].some((p) => p.textContent.includes('Too small'))")
    check("not for me saved, its reason as a comment", db["picks"][ids[1]]["vote"]["Seb"]["up"] is False and [c["text"] for c in said(1)] == ["Too small"])
    check("the reasons step aside once one is given", await row(1).locator(".why .chips").count() == 0)
    await row(1).locator(".shut").click()

    # the others vote and write too (arrives from the database): three "not for me" still hide nothing.
    # A vote under a name that isn't one of the four is ignored; a comment saved on a vote (before 20 Dec) still shows.
    for n, (who_, up, text) in enumerate([("Luca", False, "Kitchen is tiny"), ("Thomas", False, ""), ("Jamie", True, ""), ("Only one photo and b", True, "")]):
        put(db, f"/picks/{ids[1]}/vote/{who_}", {"up": up, "text": text, "at": 2000000000000 + n})
    put(db, f"/picks/{ids[1]}/said/2000000000009-abc123", {"by": "Jamie", "text": "I like it", "at": 2000000000009})
    put(db, f"/picks/{ids[0]}/vote/Luca", {"up": True, "text": "", "at": 2000000000000})
    await page.evaluate("reload()")
    await page.wait_for_function("(id) => { const n = document.querySelector(`.row[data-id='${id}'] .act.down .n`); return n && n.textContent === '3'; }", arg=ids[1])
    check("not for me never hides a home", await count("Active") == active and await row(1).count() == 1)
    check("a home with a like is on the wishlist", await count("Wishlist") == 2)
    check("a made-up name counts for nothing", await row(1).locator(".act.up .n").inner_text() == "1")
    check("cards are still all the same height", await page.evaluate(same))
    check("page is still not wider than the screen", await page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    check("the row of buttons still fits", await page.evaluate(fits))
    if SHOTS:
        await page.evaluate("scrollTo(0, document.querySelector('.row').offsetTop - 8)")
        await page.screenshot(path=str(SHOTS / f"cards-{width}.png"))

    # the line of names opens the comments
    await row(1).locator(who).click()
    text = await row(1).locator(".why").inner_text()
    check("comments list everyone's, and who has voted", all(x in text for x in ("Too small", "Kitchen is tiny", "I like it", "Jamie likes it", "Not for Seb, Luca and Thomas")))
    if SHOTS:
        await row(1).screenshot(path=str(SHOTS / f"thread-{width}.png"))
    check("only my own comment can be deleted", await row(1).locator(".sayline .mini").count() == 1)
    await row(1).locator(".sayline .mini").click()
    await page.wait_for_function("![...document.querySelectorAll('.sayline')].some((p) => p.textContent.includes('Too small'))")
    check("deleting my comment leaves the others", [c["text"] for c in said(1)] == ["I like it"] and db["picks"][ids[1]]["vote"]["Luca"]["text"] == "Kitchen is tiny")
    await page.locator(".toast .undo").click()
    await page.wait_for_function("[...document.querySelectorAll('.sayline')].some((p) => p.textContent.includes('Too small'))")
    check("Undo brings the comment back", [c["text"] for c in said(1)] == ["Too small", "I like it"])
    await row(1).locator(".sayline .mini").click()
    await page.wait_for_function("![...document.querySelectorAll('.sayline')].some((p) => p.textContent.includes('Too small'))")
    check("names on the card are never cut short", await row(1).locator(who + " .side.up, " + who + " .side.down").evaluate_all("(a) => a.every((x) => x.scrollWidth <= x.clientWidth + 1)"))
    check("the comments fit the card", await row(1).locator(".why").evaluate("(w) => w.scrollWidth <= w.clientWidth + 1"))
    if phone:
        check("opening the comments doesn't raise the keyboard", await page.evaluate("document.activeElement.className") != "whytext")

    # switching my vote, and taking it back
    await row(1).locator(".act.up").click()
    await page.wait_for_function("(id) => document.querySelector(`.row[data-id='${id}'] .act.up`).getAttribute('aria-pressed') === 'true'", arg=ids[1])
    check("pressing Like switches my vote", db["picks"][ids[1]]["vote"]["Seb"]["up"] is True and await row(1).locator(".act.down .n").inner_text() == "2")
    await row(1).locator(".act.up").click()
    await page.wait_for_function("(id) => document.querySelector(`.row[data-id='${id}'] .act.up`).getAttribute('aria-pressed') === 'false'", arg=ids[1])
    check("pressing it again takes it back", "Seb" not in db["picks"][ids[1]]["vote"])
    await row(1).locator(".shut").click()

    # the wrong name is put right from the top of the page
    await page.locator("#me").click()
    check("my name is marked in the list", await page.locator("dialog.who .chip[aria-pressed='true']").inner_text() == "Seb")
    await page.locator("dialog.who .chip", has_text="Thomas").click()
    await row(2).locator(".act.up").click()
    await page.wait_for_function("(id) => document.querySelector(`.row[data-id='${id}'] .act.up`).getAttribute('aria-pressed') === 'true'", arg=ids[2])
    check("after changing the name, likes are saved under the new one", list(db["picks"][ids[2]]["vote"]) == ["Thomas"] and await page.locator("#me").inner_text() == "Thomas")
    await row(2).locator(".act.up").click()
    await page.locator("#me").click()
    await page.locator("dialog.who .chip", has_text="Seb").click()

    # Remove is in the "..." menu and asks first; Cancel changes nothing; Remove takes it off Active and the Wishlist but keeps the votes
    check("the menu is shut until pressed", await row(1).locator(".menu").is_hidden())
    await row(1).locator(".act.dots").click()
    await row(1).locator(".menuitem").click()
    await page.locator("dialog.who .go.plain").click()
    check("Cancel removes nothing", "removed" not in db["picks"][ids[1]] and await count("Active") == active)
    await row(1).locator(".act.dots").click()
    if SHOTS:
        await page.screenshot(path=str(SHOTS / f"menu-{width}.png"))
    await row(1).locator(".menuitem").click()
    if SHOTS:
        await page.screenshot(path=str(SHOTS / f"remove-{width}.png"))
    await page.locator("dialog.who .go.danger").click()
    await page.wait_for_function("(n) => +[...document.querySelectorAll('.tab')].find((b) => b.firstChild.textContent === 'Active').querySelector('.n').textContent === n", arg=active - 1)
    check("removed home leaves Active and the Wishlist", db["picks"][ids[1]]["removed"]["by"] == "Seb" and await row(1).count() == 0 and await count("Wishlist") == 1)
    await page.locator(".toast .undo").click()
    await page.wait_for_function("(n) => +[...document.querySelectorAll('.tab')].find((b) => b.firstChild.textContent === 'Active').querySelector('.n').textContent === n", arg=active)
    check("Undo puts it straight back", "removed" not in db["picks"][ids[1]] and await row(1).count() == 1)
    await row(1).locator(".act.dots").click()
    await row(1).locator(".menuitem").click()
    await page.locator("dialog.who .go.danger").click()
    await page.wait_for_function("(n) => +[...document.querySelectorAll('.tab')].find((b) => b.firstChild.textContent === 'Active').querySelector('.n').textContent === n", arg=active - 1)
    await page.locator(".tab", has_text="All").click()
    await page.locator("#search").fill(await page.evaluate("(id) => rows.find((r) => r.id === id).title", ids[1]))
    check("under All, marked Removed by Seb", "REMOVED BY SEB" in (await row(1).locator(".tags").inner_text()).upper())
    if SHOTS:
        await row(1).screenshot(path=str(SHOTS / f"removed-{width}.png"))
    if phone:
        check("Put back is big enough to tap", await row(1).locator(".tag.back").evaluate("(b) => { const r = b.getBoundingClientRect(), a = getComputedStyle(b, '::after'); return r.height - parseFloat(a.top) - parseFloat(a.bottom) >= 32; }"))
    await row(1).locator(".tag.back").click()
    await page.locator("#search").fill("")
    check("Put back returns it, votes and comments kept", "removed" not in db["picks"][ids[1]] and await count("Active") == active and db["picks"][ids[1]]["vote"]["Luca"]["text"] == "Kitchen is tiny" and len(said(1)) == 1)

    # the wishlist tab: most hearts first, filters hidden
    await page.locator(".tab", has_text="Wishlist").click()
    check("wishlist: most hearts first, filters hidden", await page.evaluate("[...document.querySelectorAll('.row')].map((r) => r.dataset.id)") == [ids[0], ids[1]] and await page.locator("#filters").is_hidden())
    if SHOTS:
        await page.screenshot(path=str(SHOTS / f"wishlist-tab-{width}.png"))

    # the map shows the picked home's card with the same buttons
    await page.locator(".tab", has_text="Active").click()
    await page.locator(".viewbtn", has_text="Map").click()
    await page.wait_for_function("window.HouseMap.pinsOnScreen().length > 0", timeout=30000)
    x, y = (await page.evaluate("window.HouseMap.pinsOnScreen()"))[0]
    await page.mouse.click(x, y)
    await page.wait_for_selector(".mapcard .row .act.up")
    await page.locator(".mapcard .row .act.down").click()
    await page.wait_for_selector(".mapcard .row .why .chips")
    check("Not for me works on the map's card", True)
    check("no script errors", not errors)
    await b.close()


async def main():
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"], cwd=REPO, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        async with async_playwright() as p:
            for width, height, phone in ((390, 844, True), (360, 740, True), (1084, 900, False)):
                await run(p, width, height, phone)
        print("all passed")
    finally:
        srv.kill()


asyncio.run(main())
