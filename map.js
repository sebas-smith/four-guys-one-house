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
(function () {
  "use strict";
  const LEAFLET = "https://unpkg.com/leaflet@1.9.4/dist/leaflet";
  // The drawn search area: POINTS in scripts/search_area.py.
  const AREA = [
    [51.4660, -0.2280], [51.4850, -0.2300], [51.4870, -0.2450], [51.4790, -0.2560], [51.4820, -0.2700], [51.4850, -0.2800],
    [51.4885, -0.2865], [51.4950, -0.2800], [51.5010, -0.2700], [51.5080, -0.2560], [51.5150, -0.2530], [51.5195, -0.2450],
    [51.5195, -0.2300], [51.5160, -0.2180], [51.5080, -0.2050], [51.5000, -0.2030], [51.4965, -0.1920], [51.4935, -0.1840],
    [51.4850, -0.1820], [51.4800, -0.1780], [51.4815, -0.1680], [51.4830, -0.1550], [51.4840, -0.1430], [51.4760, -0.1370],
    [51.4700, -0.1300], [51.4630, -0.1250], [51.4520, -0.1300], [51.4450, -0.1350], [51.4350, -0.1400], [51.4200, -0.1500],
    [51.4150, -0.1650], [51.4160, -0.1750], [51.4310, -0.1750], [51.4320, -0.1930], [51.4400, -0.1930], [51.4400, -0.2150],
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

  let map, L, box, canvas, layer, pins = new Map(), homes = [], opt = {}, picked = null, walk, workplaces = [], stations = [], lines = [], cardBox, chips, key;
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
  function icon(r, n) {
    const s = says(r), on = picked === r.id, big = on || map.getZoom() >= ZOOM_NUMBERS;
    const dx = big ? 0 : [0, 13, -13, 0, 13, -13][n % 6], dy = big ? -22 * n : [0, -9, -9, -18, -27, -27][n % 6];
    const cls = `pin ${big ? "pill" : "dot"} ${s.tone}${on ? " on" : ""}`;
    return L.divIcon({ className: "", html: `<span class="${cls}" style="--dx:${dx}px;--dy:${dy}px">${big ? s.text : ""}</span>`, iconSize: [0, 0] });
  }
  // Pins are made once per list of homes (place); after that only the ones that change get a new face (restyle):
  // rebuilding every pin on each zoom or tap is what made the map drag on phones.
  function place() {
    layer.clearLayers(); pins.clear();
    const n = stacks();
    for (const r of homes) {
      const m = L.marker(r.loc, { icon: icon(r, n.get(r.id)), keyboard: true, title: r.title, zIndexOffset: picked === r.id ? 2000 : 0 });
      m.on("click", () => select(r.id)); m.addTo(layer); pins.set(r.id, [m, r, n.get(r.id)]);
    }
    walkLine();
  }
  function restyle(ids) {
    for (const id of ids || pins.keys()) {
      const p = pins.get(id);
      if (p) { p[0].setIcon(icon(p[1], p[2])); p[0].setZIndexOffset(picked === id ? 2000 : 0); }
    }
  }
  function draw() {
    if (picked && !homes.some((r) => r.id === picked)) { picked = null; canvas.classList.remove("picking"); }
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
    const [m, r] = pins.get(picked), st = r.station && stations.find((s) => s.name === r.station.name);
    if (st) walk = L.polyline([m.getLatLng(), [st.lat, st.lon]], { className: "walkline", weight: 2.5, dashArray: "2 7", lineCap: "round", interactive: false }).addTo(map);
  }
  function select(id) {
    const before = picked;
    picked = id && pins.has(id) ? id : null;
    restyle([before, picked]); walkLine();
    canvas.classList.toggle("picking", !!picked);  // the other pins step back
    if (!picked) { hint(); return; }
    const [m, r] = pins.get(picked);
    map.panInside(m.getLatLng(), { padding: [70, 60] });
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
    for (const [n, z] of [["lines", 350], ["names", 355], ["area", 360], ["stops", 370]]) { map.createPane(n).style.zIndex = z; map.getPane(n).style.pointerEvents = "none"; }
    const name = BACKGROUNDS[query.get("bg")] ? query.get("bg") : DEFAULT_BG, apiKey = query.get("key") || KEYS[name] || "";
    let tiles = [];
    const paint = () => {
      const shade = dark() ? "dark" : "light";
      let bg = BACKGROUNDS[name][shade];
      if (bg.key && !apiKey) bg = BACKGROUNDS[NO_KEY_BG][shade];
      tiles.forEach((t) => t.remove());
      const o = { subdomains: bg.sub || "abc", maxZoom: 18, maxNativeZoom: bg.native || 18, updateWhenZooming: !phone(), keepBuffer: phone() ? 1 : 2 };
      tiles = [L.tileLayer(bg.url.replace("{key}", encodeURIComponent(apiKey)), { ...o, attribution: bg.by + "; lines from OpenStreetMap" }).addTo(map)];
      if (bg.labels) tiles.push(L.tileLayer(bg.labels, { ...o, pane: "names" }).addTo(map));  // place names, above the lines
    };
    paint(); matchMedia("(prefers-color-scheme: dark)").addEventListener("change", paint);
    L.polygon(AREA, { pane: "area", className: "maparea", fill: false, weight: 2, dashArray: "6 6", interactive: false }).addTo(map);
    layer = L.layerGroup().addTo(map);
    map.fitBounds(L.latLngBounds(AREA), { padding: [10, 10] });
    // Only crossing a threshold changes anything: pins swap dot for number, stations and their names come and go,
    // the lines fade. Other zooms leave everything as it is.
    const stops = L.layerGroup(), stopNames = L.layerGroup();
    let wasBig = null, wasNamed = null;
    const zoomed = (force) => {
      const z = map.getZoom(), big = z >= ZOOM_NUMBERS, named = z >= ZOOM_NAMES;
      if (big !== wasBig || force) {
        canvas.classList.toggle("numbers", big);
        for (const l of lines) l.setStyle({ opacity: (big ? 1 : 0.5) * l.options.full });  // fainter in the first, wide view
        if (big) stops.addTo(map); else stops.remove();
        if (wasBig !== null && big !== wasBig) restyle();
      }
      if (named !== wasNamed) { canvas.classList.toggle("names", named); if (named) stopNames.addTo(map); else stopNames.remove(); }
      wasBig = big; wasNamed = named;
    };
    map.on("zoomend", () => zoomed());
    map.on("click", () => select(null));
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
      stations = d;
      // drawn on one canvas, and only added to the map once zoomed in (names later still)
      const paper = L.canvas({ pane: "stops", padding: 0.3 }), look = getComputedStyle(canvas);
      const ink = look.getPropertyValue("--ink").trim() || "#888", card = look.getPropertyValue("--card").trim() || "#fff";
      for (const s of d.filter((s) => near(s.lat, s.lon))) {
        L.circleMarker([s.lat, s.lon], { renderer: paper, radius: 3.5, weight: 1.5, color: ink, fillColor: card, fillOpacity: 1, interactive: false }).addTo(stops);
        L.tooltip([s.lat, s.lon], { content: s.name, pane: "stops", permanent: true, direction: "right", offset: [6, 0], className: "stopname" }).addTo(stopNames);
      }
      walkLine();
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
    },
  };
})();
