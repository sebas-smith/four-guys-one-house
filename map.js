// The map view of the main site (window.HouseMap). app.js shows it in place of the list when "Map" is picked:
// the same tab, filters and search decide which homes are on it.
//
//   HouseMap.show(box, homes, { card, each, standout, target, max, pick })   draw (or redraw) the homes in `box`
//     card(home) -> the home's card element; each(home) -> rent each or null; standout(home) -> true/false;
//     target / max -> the rent-each limits for green and amber; pick -> a home id to open the map on.
//
// What you see: a calm background, the search area outlined, the Tube and rail lines that run through it,
// its stations (once zoomed in a little), the workplaces, and one pin per home. Zoomed out a pin is a dot;
// zoomed in it is a number: the rent each, or the minutes to a workplace when one is picked from the row of
// chips above the map. A key in the corner says what the colours mean. Tap a pin and the home's usual card
// appears under the map, with a dotted line from the home to its station. Tap the map to close it.
//
// Leaflet is only loaded the first time the map is opened, so the list stays fast.
//
// Speed (7 Dec, for phones): the pins, the stations and their names are painted on ONE canvas laid over the map
// (paint), not made as an element each. Leaflet moves every marker element on every frame of a pinch, which
// froze phones with a few hundred homes; painting them all takes about a millisecond. Each pin face is drawn
// once and kept (sprite). The canvas is a bit bigger than the map and is dragged along with it, so a drag
// paints nothing (when it ends, a second canvas is painted in the new place and the two change over); a zoom paints every frame, which keeps the pins their size. A tap is matched to a pin by its
// position (hit). Measured with a phone-sized Chrome slowed four times: see README "Map speed".
(function () {
  "use strict";
  const LEAFLET = "https://unpkg.com/leaflet@1.9.4/dist/leaflet";
  // The drawn search area: POINTS in scripts/search_area.py.
  const AREA = [
    [51.4660, -0.2280], [51.4850, -0.2300], [51.4870, -0.2450], [51.4790, -0.2560], [51.4820, -0.2700], [51.4850, -0.2800],
    [51.4885, -0.2865], [51.4950, -0.2800], [51.5010, -0.2700], [51.5080, -0.2560], [51.5150, -0.2530], [51.5195, -0.2450],
    [51.5195, -0.2300], [51.5160, -0.2180], [51.5080, -0.2050], [51.5000, -0.2030], [51.4965, -0.1920], [51.4935, -0.1840],
    [51.4850, -0.1820], [51.4800, -0.1780], [51.4815, -0.1680], [51.4830, -0.1550], [51.4840, -0.1430], [51.4760, -0.1370],
    [51.4700, -0.1300], [51.4630, -0.1250], [51.4520, -0.1300], [51.4435, -0.1300], [51.4430, -0.1345], [51.4350, -0.1360], [51.4300, -0.1345], [51.4205, -0.1365], [51.4175, -0.1440], [51.4200, -0.1500],
    [51.4150, -0.1650], [51.4160, -0.1750], [51.4225, -0.1750], [51.4240, -0.1830], [51.4265, -0.1850], [51.4315, -0.1850], [51.4320, -0.1930], [51.4400, -0.1930], [51.4400, -0.2150],
    [51.4430, -0.2500], [51.4550, -0.2550], [51.4650, -0.2450],
  ];
  // Lines and stations are only drawn inside the area and about a kilometre around it.
  const lats = AREA.map((p) => p[0]), lons = AREA.map((p) => p[1]);
  const NEAR = { s: Math.min(...lats) - 0.010, n: Math.max(...lats) + 0.010, w: Math.min(...lons) - 0.016, e: Math.max(...lons) + 0.016 };
  const near = (lat, lon) => lat >= NEAR.s && lat <= NEAR.n && lon >= NEAR.w && lon <= NEAR.e;

  // Backgrounds. The default is CARTO's, with Seb's free key (6 Dec 2026; personal use, 5 million tiles a month;
  // a map key is public by nature). "?bg=name" in the address tries another; those marked `key` need a key, from
  // KEYS or "&key=..." in the address; without one they fall back to "grey", which needs none.
  const OSM = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';
  const ESRI = (s) => ({ url: `https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/${s}_Base/MapServer/tile/{z}/{y}/{x}`,
    labels: `https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/${s}_Reference/MapServer/tile/{z}/{y}/{x}`, native: 16, by: `Tiles &copy; Esri, HERE, Garmin, ${OSM}` });
  const CARTO = (s) => ({ url: `https://{s}.basemaps.cartocdn.com/${s}/{z}/{x}/{y}{r}.png?key={key}`, sub: "abcd", key: true, by: `${OSM} &copy; <a href="https://carto.com/attributions">CARTO</a>` });
  const STADIA = (s) => ({ url: `https://tiles.stadiamaps.com/tiles/${s}/{z}/{x}/{y}{r}.png`,
    by: `&copy; <a href="https://stadiamaps.com/attribution/">Stadia Maps</a> &copy; <a href="https://openmaptiles.org/">OpenMapTiles</a> ${OSM}` });
  const THUNDER = (s) => ({ url: `https://api.thunderforest.com/${s}/{z}/{x}/{y}{r}.png?apikey={key}`, key: true, by: `&copy; <a href="https://www.thunderforest.com/">Thunderforest</a>, ${OSM}` });
  const BACKGROUNDS = {
    grey: { light: ESRI("World_Light_Gray"), dark: ESRI("World_Dark_Gray") },                    // no key
    osm: { light: { url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png", by: OSM }, dark: ESRI("World_Dark_Gray") },  // no key, no dark style
    smooth: { light: STADIA("alidade_smooth"), dark: STADIA("alidade_smooth_dark") },           // no key, but the site's address must be registered with Stadia
    calm: { light: CARTO("light_all"), dark: CARTO("dark_all") },                                // free key (the default)
    transport: { light: THUNDER("transport"), dark: THUNDER("transport-dark") },                 // free key; draws rail and stations strongly
  };
  const DEFAULT_BG = "calm", NO_KEY_BG = "grey";
  const KEYS = { calm: "cb1_5m2w_1_e5902f6fc1a022aca67dfe75" };
  const WEIGHT = { Tube: 3, Overground: 3, Elizabeth: 3, Rail: 1.6, Tram: 2, DLR: 2 };
  const ZOOM_NUMBERS = 12.5;  // from this zoom a pin shows its number (and stations appear); below it, a dot
  const ZOOM_NAMES = 14;      // from this zoom stations are named
  const MINUTES = [40, 55];   // journey time: green up to the first, amber up to the second
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
  const dark = () => matchMedia("(prefers-color-scheme: dark)").matches;
  const phone = () => matchMedia("(max-width: 640px)").matches;
  const query = new URLSearchParams(location.search);
  const money = (n) => "£" + Math.round(n).toLocaleString("en-GB");

  let leaflet;  // promise for window.L; cleared if the load fails, so the next try starts again
  function loadLeaflet() {
    if (!leaflet) leaflet = new Promise((ok, fail) => {
      const css = el("link"); css.rel = "stylesheet"; css.href = LEAFLET + ".css"; document.head.append(css);
      const js = el("script"); js.src = LEAFLET + ".js"; js.onload = () => ok(window.L); js.onerror = () => { js.remove(); fail(new Error("Leaflet didn't load")); };
      document.head.append(js);
    });
    return leaflet;
  }
  const getJSON = (name) => fetch(`data/${name}.json`).then((r) => r.ok ? r.json() : Promise.reject(r.status));

  let map, L, box, canvas, pins = new Map(), order = [], homes = [], opt = {}, picked = null, walk, workplaces = [], stations = [], lines = [], cardBox, chips, key;
  let sheets = [], front = 0, waiting = 0, ctx, ratio = 1, look = null, sprites = new Map(), drawn = [], gliding = 0, corner = null, spare = null, paintedZoom = null;
  let mode = "rent";
  try { mode = localStorage.getItem("fgoh-pins") || "rent"; } catch {}
  // How to get to a workplace that isn't a drive: the three ways commutes.py times.
  const WAYS = [["transit", "Public transport", "by public transport"], ["lime", "Lime to station", "Lime bike to a station, then on"], ["cycle", "Cycle", "cycling all the way"]];
  let way = "transit";
  try { way = localStorage.getItem("fgoh-way") || "transit"; } catch {}
  if (!WAYS.some(([k]) => k === way)) way = "transit";
  function minutes(r, id) {
    const w = workplaces.find((w) => w.id === id);
    if (!homes.some((r) => r.commute_cycle || r.commute_lime)) return r.commute ? r.commute[id] : null;  // no bike times yet
    if (w && w.mode !== "drive" && way === "lime") return r.commute_lime && r.commute_lime[id] ? r.commute_lime[id][0] : null;
    if (w && w.mode !== "drive" && way === "cycle") return r.commute_cycle ? r.commute_cycle[id] : null;
    // a drive: with the usual traffic when we have it
    if (w && w.mode === "drive" && r.commute_traffic && r.commute_traffic[id] != null) return r.commute_traffic[id];
    return r.commute ? r.commute[id] : null;
  }
  // What a pin says and its colour, in the current mode.
  function says(r) {
    if (mode === "rent") {
      const e = opt.each(r);
      return e == null ? { text: "?", tone: "none" } : { text: money(e), tone: e <= opt.target ? "good" : e <= opt.max ? "warn" : "bad" };
    }
    const m = minutes(r, mode);
    return m == null ? { text: "?", tone: "none" } : { text: m + " min", tone: m <= MINUTES[0] ? "good" : m <= MINUTES[1] ? "warn" : "bad" };
  }
  // Pins are never grouped (Seb, 6 Dec: tried counts for close homes, preferred every home on its own). Homes
  // pinned on exactly the same spot (a postcode's centre) are fanned out by a few pixels, whatever the zoom, so
  // each can be tapped: `n` is the home's place in its stack (0 for a home on its own).
  function stacks() {
    const at = new Map(), n = new Map();
    for (const r of [...homes].sort((a, b) => a.id.localeCompare(b.id))) {
      const k = r.loc.map((x) => x.toFixed(4)).join(), i = at.get(k) || 0;
      at.set(k, i + 1); n.set(r.id, i);
    }
    return n;
  }
  // Colours and font, read from the page's styles (again after a light/dark change).
  const TONE = { good: "#1d7a43", warn: "#b06a00", bad: "#b3261e" };
  function colours() {
    if (!look) {
      const c = getComputedStyle(canvas), v = (n, d) => c.getPropertyValue(n).trim() || d;
      look = { card: v("--card", "#fff"), ink: v("--ink", "#222"), muted: v("--muted", "#777"), font: c.fontFamily || "sans-serif" };
    }
    return look;
  }
  // A picture drawn once and kept: `draw(g)` paints into a w x h box with `pad` of spare room around it (shadows).
  function sprite(k, w, h, pad, draw) {
    let s = sprites.get(k);
    if (!s) {
      const img = el("canvas"); img.width = Math.ceil((w + 2 * pad) * ratio); img.height = Math.ceil((h + 2 * pad) * ratio);
      const g = img.getContext("2d"); g.scale(ratio, ratio); g.translate(pad, pad); draw(g);
      sprites.set(k, s = { img, w, h, pad });
    }
    return s;
  }
  const lozenge = (g, x, y, w, h) => { const r = h / 2; g.beginPath(); g.arc(x + r, y + r, r, Math.PI / 2, Math.PI * 1.5); g.arc(x + w - r, y + r, r, -Math.PI / 2, Math.PI / 2); g.closePath(); };
  // A pin's face: a dot when zoomed out, its number in a pill when zoomed in; the picked home's is bigger and ringed.
  function face(text, tone, big, on) {
    const k = (on ? "on|" : big ? "pill|" : "dot|") + tone + "|" + text;
    if (sprites.has(k)) return sprites.get(k);
    const c = colours(), font = `700 ${on ? 14 : 12.5}px ${c.font}`;
    let w = 14;
    if (big) { ctx.font = font; w = Math.ceil(ctx.measureText(text).width) + (on ? 26 : 20); }
    const h = big ? (on ? 28 : 24) : 14;
    return sprite(k, w, h, on ? 16 : 7, (g) => {
      g.shadowColor = `rgb(0 0 0 / ${on ? 0.5 : 0.4})`; g.shadowBlur = (on ? 10 : 4) * ratio; g.shadowOffsetY = (on ? 3 : 1) * ratio;
      if (on) { lozenge(g, -3, -3, w + 6, h + 6); g.fillStyle = c.ink; g.fill(); g.shadowColor = "transparent"; }
      lozenge(g, 0, 0, w, h); g.fillStyle = on ? "#fff" : c.card; g.fill(); g.shadowColor = "transparent";
      lozenge(g, 2, 2, w - 4, h - 4); g.fillStyle = TONE[tone] || c.muted; g.fill();
      if (big) { g.font = font; g.fillStyle = "#fff"; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(text, w / 2, h / 2 + 0.5); }
    });
  }
  function stopDot() {
    const c = colours();
    return sprite("stop", 9, 9, 1, (g) => { g.beginPath(); g.arc(4.5, 4.5, 3.5, 0, Math.PI * 2); g.fillStyle = c.card; g.fill(); g.lineWidth = 1.5; g.strokeStyle = c.ink; g.stroke(); });
  }
  function stopName(name) {
    if (sprites.has("name|" + name)) return sprites.get("name|" + name);
    const c = colours(), font = `600 11.5px ${c.font}`;
    ctx.font = font;
    return sprite("name|" + name, Math.ceil(ctx.measureText(name).width), 14, 3, (g) => {
      g.font = font; g.textBaseline = "middle"; g.lineJoin = "round"; g.lineWidth = 3; g.strokeStyle = c.card; g.strokeText(name, 0, 7.5);
      g.fillStyle = c.ink; g.fillText(name, 0, 7.5);
    });
  }
  const stamp = (s, x, y) => ctx.drawImage(s.img, Math.round((x - s.pad) * ratio) / ratio, Math.round((y - s.pad) * ratio) / ratio, s.img.width / ratio, s.img.height / ratio);  // on whole screen pixels: sharp
  // The canvas is the map's size plus a margin (`spare`) all round, and lies in the map's own moving layer:
  // dragging the map drags it too. Places on it are in the map's "layer" coordinates, less its `corner`.
  function resize() {
    const size = map.getSize(), now = Math.min(window.devicePixelRatio || 1, 2);
    if (now !== ratio) { ratio = now; sprites.clear(); }
    spare = L.point(Math.round(size.x * 0.3), Math.round(size.y * 0.3));
    const w = Math.round((size.x + 2 * spare.x) * ratio), h = Math.round((size.y + 2 * spare.y) * ratio);
    for (const sh of sheets) if (sh.el.width !== w || sh.el.height !== h) {
      sh.el.width = w; sh.el.height = h; sh.el.style.width = size.x + 2 * spare.x + "px"; sh.el.style.height = size.y + 2 * spare.y + "px"; sh.zoom = null;
    }
    paint();
  }
  // Paint the stations (once zoomed in), their names (closer still) and the pins. `at` says where a place is in
  // the map's layer: the map's own answer, or a point on the way there while a zoom is gliding (glide).
  function paint(at) {
    if (!ctx || !spare) return;
    at = typeof at === "function" ? at : (ll) => map.latLngToLayerPoint(ll);
    const size = map.getSize(), z = map.getZoom(), big = z >= ZOOM_NUMBERS, named = z >= ZOOM_NAMES;
    const W = size.x + 2 * spare.x, H = size.y + 2 * spare.y;
    // There are two canvases, one showing. While the map only zooms the showing one stays where it is and is
    // painted again. After a drag the picture has to move: it is painted on the hidden canvas, in the new place,
    // and the two change over a frame later (settle). Moving and repainting one canvas at once made the pins
    // flash on phones at the end of every drag: for a frame it showed the old picture in the new place.
    settle();
    let sh = sheets[front];
    corner = map.containerPointToLayerPoint([-spare.x, -spare.y]); paintedZoom = z;
    if (!sh.corner || !sh.corner.equals(corner)) {
      if (sh.zoom !== z) sh.el.style.visibility = "hidden";  // its picture is of another zoom: no use meanwhile
      sh = sheets[1 - front]; sh.corner = corner; L.DomUtil.setPosition(sh.el, corner);
      waiting = requestAnimationFrame(settle);
    }
    sh.zoom = z; ctx = sh.g;
    const seen = (p, m) => p.x > corner.x - m && p.y > corner.y - m && p.x < corner.x + W + m && p.y < corner.y + H + m;
    ctx.setTransform(ratio, 0, 0, ratio, -corner.x * ratio, -corner.y * ratio);
    ctx.clearRect(corner.x, corner.y, W, H);
    if (big) for (const s of stations) {
      if (!s.near) continue;
      const p = at(s.ll);
      if (!seen(p, 200)) continue;
      stamp(stopDot(), p.x - 4.5, p.y - 4.5);
      if (named) stamp(stopName(s.name), p.x + 9, p.y - 7);
    }
    drawn = [];
    let top = null;
    for (const pin of order) {
      const on = picked === pin.r.id, pill = on || big, n = pin.n, p = at(pin.ll);
      if (!seen(p, 120)) continue;
      const f = face(pill ? pin.s.text : "", pin.s.tone, pill, on);
      const x = p.x + (pill ? 0 : [0, 13, -13, 0, 13, -13][n % 6]), y = p.y + (pill ? -22 * n : [0, -9, -9, -18, -27, -27][n % 6]);
      const d = { pin, x, y, w: f.w, h: f.h, f };
      if (on) { top = d; continue; }
      ctx.globalAlpha = picked ? 0.5 : 1;  // with a home picked, the others step back
      stamp(f, x - f.w / 2, y - f.h / 2); drawn.push(d);
    }
    ctx.globalAlpha = 1;
    if (top) { stamp(top.f, top.x - top.w / 2, top.y - top.h / 2); drawn.push(top); }
  }
  // The freshly painted canvas takes over from the one showing.
  function settle() {
    if (!waiting) return;
    cancelAnimationFrame(waiting); waiting = 0;
    sheets[1 - front].el.style.visibility = "visible"; sheets[front].el.style.visibility = "hidden"; front = 1 - front;
  }
  // The map moved. A drag only needs a new painting once it has used up most of the margin; a zoom always does.
  function moved() {
    if (gliding) return;
    const now = map.containerPointToLayerPoint([-spare.x, -spare.y]);
    if (map.getZoom() !== paintedZoom || Math.abs(now.x - corner.x) > spare.x * 0.7 || Math.abs(now.y - corner.y) > spare.y * 0.7) paint();
  }
  // Leaflet zooms (double tap, the buttons, the end of a pinch) by stretching the map for a quarter of a second.
  // The pins keep their size and travel with it: straight from where they are to where they will be, on the same
  // curve as Leaflet's own (cubic-bezier(0, 0, .25, 1)).
  function ease(x) {
    let lo = 0, hi = 1;
    for (let i = 0; i < 18; i++) { const u = (lo + hi) / 2; if (0.75 * (1 - u) * u * u + u * u * u < x) lo = u; else hi = u; }
    const u = (lo + hi) / 2; return 3 * (1 - u) * u * u + u * u * u;
  }
  function glide(e) {
    const began = performance.now();
    cancelAnimationFrame(gliding);
    const step = () => {
      const k = ease(Math.min(1, (performance.now() - began) / 250));
      paint((ll) => { const a = map.latLngToLayerPoint(ll), b = map._latLngToNewLayerPoint(ll, e.zoom, e.center); return L.point(a.x + (b.x - a.x) * k, a.y + (b.y - a.y) * k); });
      gliding = k < 1 ? requestAnimationFrame(step) : 0;
    };
    step();
  }
  // The pin under a tap or the pointer (`p` in layer coordinates): the topmost one it is on, else the nearest
  // within a finger's reach.
  function hit(p) {
    let near = null, best = Infinity;
    for (let i = drawn.length - 1; i >= 0; i--) {
      const d = drawn[i], dx = Math.abs(p.x - d.x), dy = Math.abs(p.y - d.y), reach = d.h > 14 ? [4, 7] : [11, 11];
      if (dx <= d.w / 2 && dy <= d.h / 2) return d.pin;
      if (dx <= d.w / 2 + reach[0] && dy <= d.h / 2 + reach[1] && dx * dx + dy * dy < best) { best = dx * dx + dy * dy; near = d.pin; }
    }
    return near;
  }
  // The pins for the current list of homes, southernmost painted last (in front), as markers were.
  function place() {
    const n = stacks();
    pins.clear();
    order = homes.map((r) => ({ r, n: n.get(r.id), ll: L.latLng(r.loc), s: says(r) })).sort((a, b) => b.ll.lat - a.ll.lat || a.n - b.n);
    for (const p of order) pins.set(p.r.id, p);
    walkLine(); paint();
  }
  // What the pins say has changed (rent each, or minutes to a workplace).
  function restyle() {
    for (const p of order) p.s = says(p.r);
    paint();
  }
  function draw() {
    if (picked && !homes.some((r) => r.id === picked)) picked = null;
    place(); hint();
  }

  // The key in the map's corner, and the line under the map when no home is picked.
  function legend() {
    const work = workplaces.find((w) => w.id === mode);
    const rows = mode === "rent"
      ? [["good", `up to ${money(opt.target)} each`], ["warn", `up to ${money(opt.max)}`], ["bad", "more"]]
      : [["good", `up to ${MINUTES[0]} min to ${work ? work.name : ""}`], ["warn", `up to ${MINUTES[1]}`], ["bad", "longer"]];
    key.textContent = "";
    for (const [tone, text] of rows) { const row = el("span", "keyrow"); row.append(el("i", "keydot " + tone), text); key.append(row); }
    if (work) key.append(el("span", "keyrow", work.mode === "drive" ? (homes.some((r) => r.commute_traffic) ? `by car, arriving ${work.arrive || "09:00"}` : "by car, without traffic") : WAYS.find(([k]) => k === way)[2]));
  }
  function hint() {
    if (picked) return;
    cardBox.textContent = "";
    if (!homes.length) cardBox.append(el("p", "maphint", "No homes match. Try another tab or filter."));
  }
  // The dotted line from the picked home to its station (redrawn when stations arrive, or the pins are redrawn).
  function walkLine() {
    if (walk) { walk.remove(); walk = null; }
    if (!picked || !pins.has(picked)) return;
    const { r, ll } = pins.get(picked), st = r.station && stations.find((s) => s.name === r.station.name);
    if (st) walk = L.polyline([ll, [st.lat, st.lon]], { className: "walkline", weight: 2.5, dashArray: "2 7", lineCap: "round", interactive: false }).addTo(map);
  }
  function select(id) {
    picked = id && pins.has(id) ? id : null;
    walkLine(); paint();
    if (!picked) { hint(); return; }
    const { r, ll } = pins.get(picked);
    map.panInside(ll, { padding: [70, 60] });
    cardBox.textContent = ""; cardBox.append(opt.card(r), ways(r));
    // on a phone the card is under the fold: bring it up beneath the map, which stays put at the top
    if (phone()) requestAnimationFrame(() => cardBox.scrollIntoView({ block: "nearest", behavior: "smooth" }));
  }
  // Under the picked home's card: how long to each workplace, and how.
  function ways(r) {
    const list = el("dl", "mapways");
    for (const w of workplaces) {
      const usual = r.commute && r.commute[w.id], lime = r.commute_lime && r.commute_lime[w.id], cycle = r.commute_cycle && r.commute_cycle[w.id];
      const rows = [], busy = r.commute_traffic && r.commute_traffic[w.id];
      if (busy != null) rows.push([busy, `by car in traffic, arriving ${w.arrive || "09:00"} on a weekday`]);
      if (usual != null) rows.push([usual, w.mode === "drive" ? "by car on clear roads" : "by public transport"]);
      if (lime) rows.push([lime[0], `Lime bike to ${lime[1]} (${lime[2]} min), then ${lime[3]}`]);
      if (cycle != null) rows.push([cycle, "cycling all the way"]);
      if (!rows.length) continue;
      const how = el("dd");
      rows.forEach(([n, text], i) => { if (i) how.append(el("br")); how.append(el("b", "", n + " min"), " " + text); });
      list.append(el("dt", "", w.name), how);
    }
    return list;
  }
  function setMode(next) {
    mode = next; try { localStorage.setItem("fgoh-pins", mode); } catch {}
    modes(); restyle(); legend();
  }
  // "Pins show": one chip for the rent each and one per workplace; one is always on.
  function modes() {
    for (const e of canvas.querySelectorAll(".work")) e.classList.toggle("on", e.dataset.id === mode);
    chips.textContent = "";
    chips.append(el("span", "pinslab", "Pins show"));
    const all = [["rent", "Rent each", "The rent each"]].concat(workplaces.map((w) => [w.id, w.name, `Minutes to ${w.full}`]));
    const now = all.some(([k]) => k === mode) ? mode : "rent";
    for (const [k, label, title] of all) {
      const b = el("button", "chip", label); b.type = "button"; b.title = title; b.setAttribute("aria-pressed", String(now === k));
      b.onclick = () => setMode(k); chips.append(b);
    }
    const work = workplaces.find((w) => w.id === now);
    const timed = homes.some((r) => r.commute_cycle || r.commute_lime);  // no bike times in the data: no choice to offer
    if (work && work.mode !== "drive" && timed) {
      chips.append(el("span", "pinsbreak"), el("span", "pinslab", "Going by"));
      for (const [k, label, title] of WAYS) {
        const b = el("button", "chip", label); b.type = "button"; b.title = title[0].toUpperCase() + title.slice(1); b.setAttribute("aria-pressed", String(way === k));
        b.onclick = () => { way = k; try { localStorage.setItem("fgoh-way", k); } catch {} modes(); restyle(); legend(); };
        chips.append(b);
      }
    }
  }

  async function build(target) {
    L = await loadLeaflet();
    box = target; box.textContent = "";
    chips = el("div", "pinsbar"); chips.setAttribute("role", "group"); chips.setAttribute("aria-label", "Pins show");
    const frame = el("div", "mapframe"); canvas = el("div", "mapcanvas");
    const fit = el("button", "mapbtn", "Whole area"); fit.type = "button"; fit.onclick = () => map.fitBounds(L.latLngBounds(AREA), { padding: [10, 10] });
    key = el("div", "mapkey");
    frame.append(canvas, fit, key);
    cardBox = el("div", "mapcard");
    box.append(chips, frame, cardBox);
    lines = [];

    map = L.map(canvas, { zoomControl: false, attributionControl: true, minZoom: 10, maxZoom: 18, zoomSnap: 0.5 });
    L.control.zoom({ position: "bottomright" }).addTo(map);
    map.attributionControl.setPrefix(false);
    for (const [n, z] of [["lines", 350], ["names", 355], ["area", 360]]) { map.createPane(n).style.zIndex = z; map.getPane(n).style.pointerEvents = "none"; }
    const name = BACKGROUNDS[query.get("bg")] ? query.get("bg") : DEFAULT_BG, apiKey = query.get("key") || KEYS[name] || "";
    let tiles = [];
    const background = () => {
      const shade = dark() ? "dark" : "light";
      let bg = BACKGROUNDS[name][shade];
      if (bg.key && !apiKey) bg = BACKGROUNDS[NO_KEY_BG][shade];
      tiles.forEach((t) => t.remove());
      const o = { subdomains: bg.sub || "abc", maxZoom: 18, maxNativeZoom: bg.native || 18, updateWhenZooming: !phone(), keepBuffer: phone() ? 1 : 2 };
      tiles = [L.tileLayer(bg.url.replace("{key}", encodeURIComponent(apiKey)), { ...o, attribution: bg.by + "; lines from OpenStreetMap" }).addTo(map)];
      if (bg.labels) tiles.push(L.tileLayer(bg.labels, { ...o, pane: "names" }).addTo(map));  // place names, above the lines
    };
    background(); matchMedia("(prefers-color-scheme: dark)").addEventListener("change", background);
    L.polygon(AREA, { pane: "area", className: "maparea", fill: false, weight: 2, dashArray: "6 6", interactive: false }).addTo(map);
    map.fitBounds(L.latLngBounds(AREA), { padding: [10, 10] });
    // The one canvas for pins, stations and names: in front of everything else on the map.
    map.createPane("pins").style.zIndex = 610; map.getPane("pins").style.pointerEvents = "none";
    cancelAnimationFrame(waiting); waiting = 0; front = 0;
    sheets = [0, 1].map(() => { const c = el("canvas", "pinpaper"); c.style.visibility = "hidden"; map.getPane("pins").append(c); return { el: c, g: c.getContext("2d"), corner: null, zoom: null }; });
    ctx = sheets[0].g;
    look = null; sprites.clear(); ratio = 0; resize();
    map.on("move", moved);  // every frame of a drag or a pinch
    map.on("moveend", paint);
    map.on("zoomanim", glide);
    map.on("resize", resize);
    matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { look = null; sprites.clear(); paint(); });
    // the faces are drawn with the page's font: draw them again once it has loaded
    if (document.fonts && document.fonts.load) Promise.all(["700 14px ", "600 11.5px "].map((f) => document.fonts.load(f + colours().font))).then(() => { sprites.clear(); paint(); }).catch(() => {});
    // The lines are fainter in the first, wide view.
    let wasBig = null;
    const zoomed = (force) => {
      const big = map.getZoom() >= ZOOM_NUMBERS;
      if (big !== wasBig || force) for (const l of lines) l.setStyle({ opacity: (big ? 1 : 0.5) * l.options.full });
      wasBig = big;
    };
    map.on("zoomend", () => { cancelAnimationFrame(gliding); gliding = 0; zoomed(); paint(); });
    map.on("click", (e) => { const p = hit(e.layerPoint); select(p ? p.r.id : null); });
    if (matchMedia("(hover: hover)").matches) map.on("mousemove", (e) => {
      const p = gliding ? null : hit(e.layerPoint);
      canvas.style.cursor = p ? "pointer" : ""; canvas.title = p ? p.r.title || "" : "";
    });
    modes(); zoomed();

    // The furniture arrives after the pins; none of it is needed for the map to work.
    getJSON("lines").then((d) => {
      const paper = L.canvas({ pane: "lines", padding: 0.3 });
      const end = (p) => p[0].toFixed(5) + "," + p[1].toFixed(5);
      for (const l of d.lines || []) {
        // only the stretches inside the area and just around it
        const parts = [];
        for (const path of l.paths) {
          let run = [];
          for (const p of path) { if (near(p[0], p[1])) run.push(p); else { if (run.length > 1) parts.push(run); run = []; } }
          if (run.length > 1) parts.push(run);
        }
        if (!parts.length) continue;
        // the track comes as thousands of short pieces: join those that follow on, so there is far less to draw
        const from = new Map(), used = new Set(), joined = [];
        parts.forEach((p, i) => { const k = end(p[0]); from.set(k, (from.get(k) || []).concat(i)); });
        parts.forEach((p, i) => {
          if (used.has(i)) return;
          used.add(i); const run = p.slice();
          for (;;) {
            const next = (from.get(end(run[run.length - 1])) || []).find((j) => !used.has(j));
            if (next == null) break;
            used.add(next); for (let k = 1; k < parts[next].length; k++) run.push(parts[next][k]);
          }
          joined.push(run);
        });
        const full = l.kind === "Rail" ? 0.6 : 0.85;
        lines.push(L.polyline(joined, { renderer: paper, color: l.colour, weight: WEIGHT[l.kind] || 2, opacity: full, full, smoothFactor: 2, interactive: false }).addTo(map));
      }
      zoomed(true);
    }).catch(() => {});
    getJSON("stations").then((d) => {
      // painted with the pins, once zoomed in (names later still): those in the area and just around it
      for (const s of d) { s.ll = L.latLng(s.lat, s.lon); s.near = near(s.lat, s.lon); }
      stations = d;
      walkLine(); paint();
    }).catch(() => {});
    getJSON("workplaces").then((d) => {
      workplaces = d;
      // a workplace's label is also a button: tap it to see the minutes to it (tap again for the rent each)
      for (const w of d) L.marker([w.lat, w.lon], { icon: L.divIcon({ className: "", html: `<span class="work" data-id="${w.id}">${w.name}</span>`, iconSize: [0, 0] }),
        keyboard: true, title: `Show the minutes to ${w.name}`, zIndexOffset: -100 }).on("click", () => setMode(mode === w.id ? "rent" : w.id)).addTo(map);
      modes(); legend(); restyle();
    }).catch(() => {});
  }

  let building, host;
  window.HouseMap = {
    async show(target, list, options) {
      opt = options; homes = list.filter((r) => Array.isArray(r.loc));
      // build once per place; again only if that place was emptied (after a failed load)
      if (!building || host !== target || (host === box && !target.contains(canvas))) { host = target; building = build(target); }
      try { await building; } catch (e) { building = null; leaflet = null; throw e; }
      map.invalidateSize(); modes(); legend();
      // opened from a card in the list: go to that home, close enough to see its street and station
      const to = opt.pick && homes.find((r) => r.id === opt.pick);
      if (to) map.setView(to.loc, Math.max(map.getZoom(), 14.5), { animate: false });
      draw();
      if (to) select(to.id);
      // drawn again with a home already open (a wishlist pick or an issue changed): show its card as it is now
      else if (picked && pins.has(picked)) { const r = pins.get(picked).r; cardBox.textContent = ""; cardBox.append(opt.card(r), ways(r)); }
    },
    // Where each pin is on the page right now, [x, y]: for tests, which can't find a painted pin any other way.
    pinsOnScreen() {
      if (!canvas) return [];
      const b = canvas.getBoundingClientRect(), size = map.getSize();
      return drawn.map((d) => map.layerPointToContainerPoint([d.x, d.y])).filter((p) => p.x >= 0 && p.y >= 0 && p.x <= size.x && p.y <= size.y).map((p) => [b.left + p.x, b.top + p.y]);
    },
  };
})();
