"""Hearts, thumbs-down, comments and Remove on the site, start to finish, in a phone-sized and a desktop-sized Chrome. The shared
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
    clear = """[...document.querySelectorAll('.row')].every((r) => {
        const a = r.querySelector('.acts').getBoundingClientRect(), t = [...r.querySelectorAll('.tag')].map((x) => x.getBoundingClientRect());
        return t.every((x) => x.left >= a.right || x.top >= a.bottom); })"""
    check("no wishlist yet", await count("Wishlist") == 0)
    check("every card is the same height", await page.evaluate(same))
    check("page is not wider than the screen", await page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    check("tabs fit their boxes", await page.evaluate("[...document.querySelectorAll('.tab')].every((t) => t.scrollWidth <= t.clientWidth + 1)"))
    ids = await page.evaluate("[...document.querySelectorAll('.row')].slice(0, 3).map((r) => r.dataset.id)")
    row = lambda i: page.locator(f".row[data-id='{ids[i]}']")
    who = ".votes.onpic" if phone else ".votes.inline"

    # the heart asks who you are once, saves, and opens the panel for a comment
    await row(0).locator(".act.up").click()
    await page.locator("dialog.who input").fill("Seb")
    await page.locator("dialog.who .go").click()
    await row(0).locator(".why .whytext").wait_for()
    v = db["picks"][ids[0]]["vote"]["Seb"]
    check("heart saved under the name", v["up"] is True and v["text"] == "" and db["people"] == {"Seb": True})
    check("card shows the count and the name", await row(0).locator(".act.up .n").inner_text() == "1" and "Seb" in await row(0).locator(who).inner_text())
    check("wishlist tab counts it", await count("Wishlist") == 1)
    check("name remembered", await page.evaluate("localStorage.getItem('fgoh-me')") == "Seb")
    await row(0).locator(".whytext").fill("Great garden")
    await row(0).locator(".why .go").click()
    await page.wait_for_function("(id) => [...document.querySelectorAll('.sayline')].some((p) => p.textContent.includes('Great garden'))", arg=ids[0])
    check("comment saved with the heart", db["picks"][ids[0]]["vote"]["Seb"] == {"up": True, "text": "Great garden", "at": v["at"]})

    # thumbs-down on another home: a reason is one tap; nothing is hidden by it
    await row(1).locator(".act.down").click()
    await row(1).locator(".why .chips").wait_for()
    check("only one panel open at a time", await page.locator(".why").count() == 1)
    check("reasons come before the text box", await page.evaluate("document.querySelector('.why .chips').getBoundingClientRect().top < document.querySelector('.whytext').getBoundingClientRect().top"))
    if SHOTS:
        await row(1).screenshot(path=str(SHOTS / f"panel-{width}.png"))
    await row(1).locator(".why .chip", has_text="Too small").click()
    await page.wait_for_function("[...document.querySelectorAll('.sayline')].some((p) => p.textContent.includes('Too small'))")
    check("thumbs-down saved with its reason", db["picks"][ids[1]]["vote"]["Seb"]["up"] is False and db["picks"][ids[1]]["vote"]["Seb"]["text"] == "Too small")
    await row(1).locator(".shut").click()

    # the others vote too (arrives from the database): three thumbs-down still hide nothing
    for n, (who_, up, text) in enumerate([("Tom", False, "Kitchen is tiny"), ("Alexander", False, ""), ("Jo", True, "I like it")]):
        put(db, f"/picks/{ids[1]}/vote/{who_}", {"up": up, "text": text, "at": 2000000000000 + n})
    put(db, f"/picks/{ids[0]}/vote/Tom", {"up": True, "text": "", "at": 2000000000000})
    await page.evaluate("reload()")
    await page.wait_for_function("(id) => { const n = document.querySelector(`.row[data-id='${id}'] .act.down .n`); return n && n.textContent === '3'; }", arg=ids[1])
    check("thumbs-down never hide a home", await count("Active") == active and await row(1).count() == 1)
    check("a home with a heart is on the wishlist", await count("Wishlist") == 2)
    check("cards are still all the same height", await page.evaluate(same))
    check("page is still not wider than the screen", await page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    if phone:
        check("labels on the photo stay clear of the heart and thumb", await page.evaluate(clear))
    if SHOTS:
        await page.evaluate("scrollTo(0, document.querySelector('.row').offsetTop - 8)")
        await page.screenshot(path=str(SHOTS / f"cards-{width}.png"))

    # the line of names opens the comments
    await row(1).locator(who).click()
    said = await row(1).locator(".why .say").inner_text()
    check("panel lists everyone and their comments", all(x in said for x in ("Seb: Too small", "Tom: Kitchen is tiny", "Alexander", "Jo: I like it")))

    # switching my vote, and taking it back
    await row(1).locator(".act.up").click()
    await page.wait_for_function("(id) => document.querySelector(`.row[data-id='${id}'] .act.up`).getAttribute('aria-pressed') === 'true'", arg=ids[1])
    check("pressing the heart switches my vote", db["picks"][ids[1]]["vote"]["Seb"]["up"] is True and await row(1).locator(".act.down .n").inner_text() == "2")
    await row(1).locator(".act.up").click()
    await page.wait_for_function("(id) => document.querySelector(`.row[data-id='${id}'] .act.up`).getAttribute('aria-pressed') === 'false'", arg=ids[1])
    check("pressing it again takes it back", "Seb" not in db["picks"][ids[1]]["vote"])

    # Remove asks first; Cancel changes nothing; Remove takes it off Active and the Wishlist but keeps the votes
    await row(1).locator(who).click()
    await row(1).locator(".why .mini.danger").click()
    await page.locator("dialog.who .go.plain").click()
    check("Cancel removes nothing", "removed" not in db["picks"][ids[1]] and await count("Active") == active)
    await row(1).locator(".why .mini.danger").click()
    if SHOTS:
        await page.screenshot(path=str(SHOTS / f"remove-{width}.png"))
    await page.locator("dialog.who .go.danger").click()
    await page.wait_for_function("(n) => +[...document.querySelectorAll('.tab')].find((b) => b.firstChild.textContent === 'Active').querySelector('.n').textContent === n", arg=active - 1)
    check("removed home leaves Active and the Wishlist", db["picks"][ids[1]]["removed"]["by"] == "Seb" and await row(1).count() == 0 and await count("Wishlist") == 1)
    await page.locator(".tab", has_text="All").click()
    await page.locator("#search").fill(await page.evaluate("(id) => rows.find((r) => r.id === id).title", ids[1]))
    check("under All, marked Removed by Seb", "REMOVED BY SEB" in (await row(1).locator(".tags").inner_text()).upper())
    if SHOTS:
        await row(1).screenshot(path=str(SHOTS / f"removed-{width}.png"))
    if phone:
        check("Put back is big enough to tap", await row(1).locator(".tag.back").evaluate("(b) => { const r = b.getBoundingClientRect(), a = getComputedStyle(b, '::after'); return r.height - parseFloat(a.top) - parseFloat(a.bottom) >= 32; }"))
    await row(1).locator(".tag.back").click()
    await page.locator("#search").fill("")
    check("Put back returns it, votes and comments kept", "removed" not in db["picks"][ids[1]] and await count("Active") == active and db["picks"][ids[1]]["vote"]["Tom"]["text"] == "Kitchen is tiny")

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
    check("thumbs-down works on the map's card", True)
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
