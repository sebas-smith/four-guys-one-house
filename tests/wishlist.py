"""The wishlist and issues on the site, start to finish, in a phone-sized and a desktop-sized Chrome. The shared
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

    active, plain = await count("Active"), await page.evaluate("document.querySelector('.row').offsetHeight")
    check("no wishlist yet", await count("Wishlist") == 0)
    check("every card is the same height", await page.evaluate("new Set([...document.querySelectorAll('.row')].map((r) => r.offsetHeight)).size === 1"))
    if phone:
        check("labels on the photo stay clear of the heart and thumb", await page.evaluate("""[...document.querySelectorAll('.row')].every((r) => {
            const a = r.querySelector('.acts').getBoundingClientRect(), t = [...r.querySelectorAll('.tag')].map((x) => x.getBoundingClientRect());
            return t.every((x) => x.left >= a.right || x.top >= a.bottom); })"""))
    check("page is not wider than the screen", await page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    check("tabs fit their boxes", await page.evaluate("[...document.querySelectorAll('.tab')].every((t) => t.scrollWidth <= t.clientWidth + 1)"))
    ids = await page.evaluate("[...document.querySelectorAll('.row')].slice(0, 3).map((r) => r.dataset.id)")

    # the heart asks who you are once, then saves
    await page.locator(".row").nth(0).locator(".act.want").click()
    await page.locator("dialog.who input").fill("Seb")
    await page.locator("dialog.who .go").click()
    await page.wait_for_selector(".row .sayline.want")
    check("heart saved under the name", ("PUT", f"/picks/{ids[0]}/want/Seb") in [(m, q) for m, q, _ in sent] and db["people"] == {"Seb": True})
    check("card says who wants it", "Wanted by Seb" in await page.locator(".row").nth(0).locator(".say").inner_text())
    check("wishlist tab counts it", await count("Wishlist") == 1)
    check("name remembered", await page.evaluate("localStorage.getItem('fgoh-me')") == "Seb")

    # the thumb opens the reasons; one tap saves; one issue keeps the home listed
    await page.locator(".row").nth(1).locator(".act.issue").click()
    if SHOTS:
        await page.locator(".row").nth(1).screenshot(path=str(SHOTS / f"form-{width}.png"))
    check("reasons come before the text box", await page.evaluate("document.querySelector('.why .chips').getBoundingClientRect().top < document.querySelector('.whytext').getBoundingClientRect().top"))
    await page.locator(".row").nth(1).locator(".why .chip", has_text="Too small").click()
    await page.wait_for_selector(".row .sayline.issue")
    check("issue saved", db["picks"][ids[1]]["issue"] == {"Seb": "Too small"})
    check("one issue keeps it on Active", await count("Active") == active)
    if SHOTS:
        await page.screenshot(path=str(SHOTS / f"wishlist-{width}.png"))

    # a typed reason on another home
    await page.locator(".row").nth(2).locator(".act.issue").click()
    await page.locator(".row").nth(2).locator(".whytext").fill("Next to a railway line")
    await page.locator(".row").nth(2).locator(".why .go").click()
    check("typed issue saved", db["picks"][ids[2]]["issue"] == {"Seb": "Next to a railway line"})

    # someone else agrees (arrives from the database): the home leaves Active and is marked under All
    put(db, f"/picks/{ids[1]}/issue/Tom", "Too small")
    await page.evaluate("reload()")
    await page.wait_for_function("(n) => +[...document.querySelectorAll('.tab')].find((b) => b.firstChild.textContent === 'Active').querySelector('.n').textContent === n", arg=active - 1)
    check("two issues take it off Active", ids[1] not in await page.evaluate("[...document.querySelectorAll('.row')].map((r) => r.dataset.id)"))
    await page.locator(".tab", has_text="All").click()
    await page.locator("#search").fill(await page.evaluate("(id) => rows.find((r) => r.id === id).title", ids[1]))
    card = page.locator(f".row[data-id='{ids[1]}']")
    check("still under All, marked Ruled out", "RULED OUT" in (await card.locator(".tags").inner_text()).upper())
    if SHOTS:
        await card.screenshot(path=str(SHOTS / f"out-{width}.png"))
    if phone:
        check("Take back is big enough to tap", await card.locator(".mini").first.evaluate("(b) => { const r = b.getBoundingClientRect(), a = getComputedStyle(b, '::after'); return r.height - parseFloat(a.top) - parseFloat(a.bottom) >= 32; }"))
    await card.locator(".mini", has_text="Take back").click()
    await page.locator("#search").fill("")
    check("taking an issue back returns it to Active", await count("Active") == active)

    # the wishlist tab, and un-wishing
    await page.locator(".tab", has_text="Wishlist").click()
    check("wishlist shows the home, filters hidden", await page.evaluate("[...document.querySelectorAll('.row')].map((r) => r.dataset.id)") == [ids[0]] and await page.locator("#filters").is_hidden())
    if SHOTS:
        await page.screenshot(path=str(SHOTS / f"wishlist-tab-{width}.png"))
    await page.locator(".row .act.want").click()
    await page.wait_for_selector(".empty")
    check("un-wishing empties it", "want" not in db["picks"].get(ids[0], {}) and await count("Wishlist") == 0)

    # the map shows the picked home's card with the same buttons
    await page.locator(".tab", has_text="Active").click()
    await page.locator(".viewbtn", has_text="Map").click()
    await page.wait_for_function("window.HouseMap.pinsOnScreen().length > 0", timeout=30000)
    x, y = (await page.evaluate("window.HouseMap.pinsOnScreen()"))[0]
    await page.mouse.click(x, y)
    await page.wait_for_selector(".mapcard .row .act.want")
    await page.locator(".mapcard .row .act.want").click()
    await page.wait_for_selector(".mapcard .row .sayline.want")
    check("heart works on the map's card", True)
    check("unpicked cards kept their height", plain == await page.evaluate("(h) => { const r = [...document.querySelectorAll('.row')].find((r) => !r.querySelector('.say')); return r ? r.offsetHeight : h; }", plain))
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
