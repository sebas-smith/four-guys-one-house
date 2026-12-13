"""Does the map flash after a move? Drags and zooms the map of this copy of the site in Chrome and watches every
frame: the background must not be thrown away and loaded again, and exactly one pin canvas must be showing,
with pins on it, in the place the map is.

    pip install playwright && playwright install chromium
    python tests/map_flash.py

Prints one line per action and exits 1 if anything flashed. (13 Dec 2026: every move reloaded the background,
because a function named `paint` inside build() hid the pin painter of the same name.)
"""
import asyncio, pathlib, subprocess, sys
from playwright.async_api import async_playwright

REPO = str(pathlib.Path(__file__).resolve().parent.parent)
PORT = 8766

WATCH = """() => {
  const w = window.__w = { frames: 0, layersGone: 0, tilesGone: 0, noSheet: 0, twoSheets: 0, blank: 0, stop: false };
  const pane = document.querySelector('.leaflet-tile-pane'), names = document.querySelector('.leaflet-names-pane');
  const mo = new MutationObserver((list) => { for (const m of list) for (const n of m.removedNodes) {
    if (n.classList && n.classList.contains('leaflet-layer')) w.layersGone++;
    if (n.tagName === 'IMG') w.tilesGone++; } });
  for (const p of [pane, names]) if (p) mo.observe(p, { childList: true, subtree: true });
  const tick = () => {
    if (w.stop) { mo.disconnect(); return; }
    w.frames++;
    const shown = [...document.querySelectorAll('.pinpaper')].filter((c) => c.style.visibility !== 'hidden');
    if (shown.length === 0) w.noSheet++;
    if (shown.length > 1) w.twoSheets++;
    if (shown.length === 1) {
      // pins in the part of the canvas that is over the map right now?
      const c = shown[0], m = document.querySelector('.mapcanvas').getBoundingClientRect(), r = c.getBoundingClientRect();
      const k = c.width / r.width, x = Math.max(0, (m.left - r.left) * k), y = Math.max(0, (m.top - r.top) * k);
      const wd = Math.min(c.width - x, m.width * k), ht = Math.min(c.height - y, m.height * k);
      let any = false;
      if (wd > 0 && ht > 0) { const d = c.getContext('2d').getImageData(x, y, wd, ht).data; for (let i = 3; i < d.length; i += 64) if (d[i]) { any = true; break; } }
      if (!any) w.blank++;
    }
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}"""
STOP = "() => { window.__w.stop = true; return window.__w; }"


async def main():
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"], cwd=REPO, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    bad = 0
    try:
        async with async_playwright() as p:
            b = await p.chromium.launch(headless=True)
            for name, opts in [("desktop", dict(viewport={"width": 1100, "height": 800})),
                               ("phone", dict(viewport={"width": 390, "height": 844}, device_scale_factor=3, is_mobile=True, has_touch=True))]:
                ctx = await b.new_context(**opts)
                page = await ctx.new_page()
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                cdp = await ctx.new_cdp_session(page)
                await page.goto(f"http://127.0.0.1:{PORT}/index.html#map")
                await page.wait_for_function("document.querySelector('.mapcanvas') && window.HouseMap.pinsOnScreen().length > 0", timeout=30000)
                await page.wait_for_timeout(3000)
                await page.evaluate("document.querySelector('.mapframe').scrollIntoView({block:'start'})")
                await page.wait_for_timeout(300)
                r = await page.evaluate("(() => { const r = document.querySelector('.mapcanvas').getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; })()")
                cx, cy = r[0] + r[2] / 2, r[1] + r[3] / 2

                async def drag(dx, dy, pause):
                    # `pause`: hold still before letting go (no throw); otherwise the map coasts on
                    if name == "phone":
                        pt = lambda i: [{"x": cx + dx * i / 20, "y": cy + dy * i / 20, "id": 1}]
                        await cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": pt(0)})
                        for i in range(1, 21):
                            await cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": pt(i)})
                            await asyncio.sleep(0.012)
                        if pause: await asyncio.sleep(0.3)
                        await cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
                    else:
                        await page.mouse.move(cx, cy); await page.mouse.down()
                        for i in range(1, 21):
                            await page.mouse.move(cx + dx * i / 20, cy + dy * i / 20); await asyncio.sleep(0.012)
                        if pause: await asyncio.sleep(0.3)
                        await page.mouse.up()

                async def drags(pause):
                    for dx, dy in [(-160, 0), (160, 40), (0, -120), (60, 120), (-30, 10)]:
                        await drag(dx, dy, pause); await asyncio.sleep(0.6)

                async def zoom(sel):
                    await page.click(sel); await asyncio.sleep(0.8)

                acts = [("drag and stop", lambda: drags(True)), ("drag and throw", lambda: drags(False)),
                        ("zoom in", lambda: zoom(".leaflet-control-zoom-in")), ("drag when zoomed in", lambda: drags(False)),
                        ("zoom out", lambda: zoom(".leaflet-control-zoom-out"))]
                for what, act in acts:
                    await page.evaluate(WATCH)
                    await act()
                    await page.wait_for_timeout(500)
                    w = await page.evaluate(STOP)
                    # a zoom may drop the old zoom's tiles; a drag drops tiles that left the screen; neither may drop a whole layer
                    fails = [k for k in ("layersGone", "noSheet", "twoSheets", "blank") if w[k]]
                    bad += len(fails)
                    print(f"{name:8s} {what:20s} frames {w['frames']:4d}  background reloaded {w['layersGone']:2d}  frames with no pin canvas {w['noSheet']:2d}, two {w['twoSheets']:2d}, empty {w['blank']:2d}  {'FLASH' if fails else 'ok'}")
                    await page.wait_for_timeout(200)
                if errors:
                    print("PAGE ERRORS:", errors[:5]); bad += 1
                await ctx.close()
            await b.close()
    finally:
        srv.kill()
    sys.exit(1 if bad else 0)


asyncio.run(main())
