"""How smooth the map is on a phone: a phone-sized Chrome with its processor slowed down drags, pinches and taps
the map of this copy of the site, and the time every frame took is printed. Run it before and after a change
to map.js:

    pip install playwright && playwright install chromium
    python tests/map_speed.py [Active|All|Standouts|Gone] [times slower, default 4] [screenshot.png]

Read "longtasks" (time the page was frozen) and ">100ms" (frames you would notice) first. It is a desktop
Chrome without a graphics chip, so it shows work done in script and layout, not a real phone's drawing speed.
"""
import asyncio, pathlib, subprocess, sys
from playwright.async_api import async_playwright

REPO = str(pathlib.Path(__file__).resolve().parent.parent)
TAB, RATE = (sys.argv[1] if len(sys.argv) > 1 else "Active"), float(sys.argv[2] if len(sys.argv) > 2 else 4)
PORT = 8765

REC = """() => { window.__f = []; window.__lt = 0; let last = performance.now();
  const tick = (t) => { window.__f.push(t - last); last = t; window.__raf = requestAnimationFrame(tick); };
  window.__raf = requestAnimationFrame(tick);
  if (!window.__po) { window.__po = new PerformanceObserver((l) => { for (const e of l.getEntries()) window.__lt += e.duration; }); window.__po.observe({ entryTypes: ["longtask"] }); } }"""
STOP = "() => { cancelAnimationFrame(window.__raf); return { f: window.__f, lt: window.__lt }; }"


def stats(name, r):
    f = sorted(r["f"][1:]) or [0]
    n = len(f)
    print(f"{name:26s} frames {n:4d}  mean {sum(f)/n:6.1f}  p50 {f[n//2]:6.1f}  p95 {f[int(n*.95)]:6.1f}  max {f[-1]:7.1f}  >33ms {sum(1 for x in f if x > 33):3d}  >100ms {sum(1 for x in f if x > 100):3d}  longtasks {r['lt']:7.0f}ms")


async def main():
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"], cwd=REPO, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        async with async_playwright() as p:
            b = await p.chromium.launch(headless=True, args=["--enable-gpu-rasterization"])
            ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=3, is_mobile=True, has_touch=True)
            page = await ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            cdp = await ctx.new_cdp_session(page)
            await page.goto(f"http://127.0.0.1:{PORT}/index.html#map")
            if TAB != "Active":
                await page.get_by_role("button", name=TAB).first.click()
            await page.wait_for_function("document.querySelector('.mapcanvas') && window.HouseMap.pinsOnScreen().length > 0", timeout=30000)
            await page.wait_for_timeout(4000)
            await page.evaluate("document.querySelector('.mapframe').scrollIntoView({block:'start'})")
            await page.wait_for_timeout(500)
            box = await page.evaluate("(() => { const r = document.querySelector('.mapcanvas').getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; })()")
            cx, cy = box[0] + box[2] / 2, box[1] + box[3] / 2
            npins = await page.evaluate("window.HouseMap.pinsOnScreen().length")
            nnodes = await page.evaluate("document.querySelector('.mapcanvas').querySelectorAll('*').length")
            print(f"tab {TAB}, processor {RATE:g} times slower, {npins} pins in view, {nnodes} elements in the map")
            await cdp.send("Emulation.setCPUThrottlingRate", {"rate": RATE})

            async def drag(dx, dy, steps=40):
                pt = lambda i: [{"x": cx - dx / 2 + dx * i / steps, "y": cy - dy / 2 + dy * i / steps, "id": 1}]
                await cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": pt(0)})
                for i in range(1, steps + 1):
                    await cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": pt(i)})
                    await asyncio.sleep(0.016)
                await cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})

            async def pinch(a, b, steps=40):
                # two fingers, from `a` px apart to `b` px apart
                pts = lambda d: [{"x": cx - d / 2, "y": cy, "id": 1}, {"x": cx + d / 2, "y": cy, "id": 2}]
                await cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": pts(a)})
                for i in range(1, steps + 1):
                    await cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": pts(a + (b - a) * i / steps)})
                    await asyncio.sleep(0.016)
                await cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})

            async def run(name, act, settle=700):
                await page.evaluate(REC)
                await act()
                await page.wait_for_timeout(settle)
                stats(name, await page.evaluate(STOP))
                await page.wait_for_timeout(300)

            async def pans():
                for dx, dy in [(-200, 0), (200, 0), (0, -150), (0, 150)]:
                    await drag(dx, dy)
                    await asyncio.sleep(0.3)

            async def pinches_in():
                await pinch(80, 240); await asyncio.sleep(0.5); await pinch(80, 240)

            async def pinches_out():
                await pinch(240, 80); await asyncio.sleep(0.5); await pinch(240, 80)

            async def tap_pins():
                # tap up to three pins that are well inside the map
                spots = await page.evaluate("""() => { const r = document.querySelector('.mapcanvas').getBoundingClientRect();
                  return window.HouseMap.pinsOnScreen().filter(([x, y]) => x > r.left + 40 && x < r.right - 40 && y > r.top + 40 && y < r.bottom - 60).slice(0, 3); }""")
                for x, y in spots:
                    await page.touchscreen.tap(x, y)
                    await asyncio.sleep(0.6)
                    await page.evaluate("document.querySelector('.mapframe').scrollIntoView({block:'start'})")
                print("   taps", len(spots), "card shown:", await page.evaluate("!!document.querySelector('.mapcard .card, .mapcard article, .mapcard > *')"))

            await run("pan (wide view)", pans)
            await run("pinch in x2", pinches_in, 1200)
            await run("pan (zoomed in)", pans)
            await run("tap 3 pins", tap_pins)
            await run("pan (home picked)", pans)
            await run("pinch out x2", pinches_out, 1200)
            if len(sys.argv) > 3:
                await page.screenshot(path=sys.argv[3])
            if errors:
                print("PAGE ERRORS:", errors[:5])
            await b.close()
    finally:
        srv.kill()


asyncio.run(main())
