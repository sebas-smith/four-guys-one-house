// The map view of the main site (window.HouseMap). app.js shows it in place of the list when "Map" is picked:
// the same tab and filters decide which homes are on it.
//
//   HouseMap.show(box, homes, { card, each, standout, onSelect })   draw (or redraw) the homes in `box`
//
// What you see: a calm background, the search area outlined, Tube and rail lines in their own colours, stations
// as small dots, the four workplaces, and one pin per home. Zoomed out a pin is a dot; zoomed in it is the rent
// each ("£875") or, when "Pins show" is set to a workplace, the minutes to get there. Tap a pin and the home's
// usual card appears under the map, with a dotted line from the home to its station. Tap the map to close it.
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
  // Backgrounds. The default needs no key. "?bg=name" in the address tries another; those marked `key` also need
  // "&key=..." (without it they fall back to the default). CARTO's tiles print "API key required" across the map
  // without one (checked 5 Dec 2026), which is why they aren't the default.
  const OSM = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';
  const ESRI = (s) => ({ url: `https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/${s}_Base/MapServer/tile/{z}/{y}/{x}`,
    labels: `https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/${s}_Reference/MapServer/tile/{z}/{y}/{x}`, native: 16, by: `Tiles &copy; Esri, HERE, Garmin, ${OSM}` });
  const CARTO = (s) => ({ url: `https://{s}.basemaps.cartocdn.com/${s}/{z}/{x}/{y}{r}.png?key={key}`, sub: "abcd", key: true, by: `${OSM} &copy; <a href="https://carto.com/attributions">CARTO</a>` });
  const STADIA = (s) => ({ url: `https://tiles.stadiamaps.com/tiles/${s}/{z}/{x}/{y}{r}.png`,
    by: `&copy; <a href="https://stadiamaps.com/attribution/">Stadia Maps</a> &copy; <a href="https://openmaptiles.org/">OpenMapTiles</a> ${OSM}` });
  const THUNDER = (s) => ({ url: `https://api.thunderforest.com/${s}/{z}/{x}/{y}{r}.png?apikey={key}`, key: true, by: `&copy; <a href="https://www.thunderforest.com/">Thunderforest</a>, ${OSM}` });
  const BACKGROUNDS = {
    grey: { light: ESRI("World_Light_Gray"), dark: ESRI("World_Dark_Gray") },                    // no key (the default)
    osm: { light: { url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png", by: OSM }, dark: ESRI("World_Dark_Gray") },  // no key, no dark style
    smooth: { light: STADIA("alidade_smooth"), dark: STADIA("alidade_smooth_dark") },           // no key, but the site's address must be registered with Stadia
    calm: { light: CARTO("light_all"), dark: CARTO("dark_all") },                                // free key
    transport: { light: THUNDER("transport"), dark: THUNDER("transport-dark") },                 // free key; draws rail and stations strongly
  };
  const DEFAULT_BG = "grey";
  const WEIGHT = { Tube: 3, Overground: 3, Elizabeth: 3, Rail: 1.6, Tram: 2, DLR: 2 };
  const ZOOM_PRICES = 12.5;  // from this zoom a pin shows its number; below it, a dot
  const MODES = [["rent", "Rent each"]];  // + one "Minutes to <workplace>" per workplace, once they're loaded
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
  const dark = () => matchMedia("(prefers-color-scheme: dark)").matches;
  const query = new URLSearchParams(location.search);

  let leaflet;  // promise for window.L
  function loadLeaflet() {
    if (!leaflet) leaflet = new Promise((ok, fail) => {
      const css = el("link"); css.rel = "stylesheet"; css.href = LEAFLET + ".css"; document.head.append(css);
      const js = el("script"); js.src = LEAFLET + ".js"; js.onload = () => ok(window.L); js.onerror = fail; document.head.append(js);
    });
    return leaflet;
  }
  const getJSON = (name) => fetch(`data/${name}.json`).then((r) => r.ok ? r.json() : Promise.reject(r.status));

  let map, L, box, layer, pins = new Map(), homes = [], opt = {}, picked = null, mode = "rent", walk, workplaces = [], stations = [], note, cardBox, modeBox;

  // What a pin says and its colour, in the current mode.
  function says(r) {
    if (mode === "rent") {
      const e = opt.each(r);
      return e == null ? { text: "?", tone: "none" } : { text: "£" + Math.round(e).toLocaleString("en-GB"), tone: e <= 1000 ? "good" : e <= 1200 ? "warn" : "bad" };
    }
    const m = r.commute && r.commute[mode];
    return m == null ? { text: "?", tone: "none" } : { text: m + " min", tone: m <= 40 ? "good" : m <= 55 ? "warn" : "bad" };
  }
  function icon(r) {
    const s = says(r), on = picked === r.id, big = on || map.getZoom() >= ZOOM_PRICES;
    const cls = `pin ${big ? "pill" : "dot"} ${s.tone}${on ? " on" : ""}${opt.standout(r) ? " star" : ""}`;
    return L.divIcon({ className: "", html: `<span class="${cls}">${big ? s.text : ""}</span>`, iconSize: [0, 0] });
  }
  // Homes pinned on exactly the same spot (a postcode's centre) are fanned out a little so each can be tapped.
  function spread(list) {
    const seen = new Map();
    return list.map((r) => {
      const k = r.loc.map((n) => n.toFixed(4)).join(), n = seen.get(k) || 0; seen.set(k, n + 1);
      if (!n) return [r, r.loc];
      const a = n * 2.4, d = 0.00022 * Math.ceil(n / 6);
      return [r, [r.loc[0] + d * Math.sin(a), r.loc[1] + d * 1.6 * Math.cos(a)]];
    });
  }
  function draw() {
    layer.clearLayers(); pins.clear();
    for (const [r, at] of spread(homes)) {
      const m = L.marker(at, { icon: icon(r), keyboard: true, title: r.title, riseOnHover: true, zIndexOffset: opt.standout(r) ? 500 : 0 });
      m.on("click", () => select(r.id)); m.addTo(layer); pins.set(r.id, [m, r]);
    }
    if (picked && !pins.has(picked)) select(null); else if (picked) pins.get(picked)[0].setZIndexOffset(2000);
    caption();
  }
  function restyle() { for (const [m, r] of pins.values()) m.setIcon(icon(r)); if (picked && pins.has(picked)) pins.get(picked)[0].setZIndexOffset(2000); }
  function caption() {
    const n = homes.length, what = mode === "rent"
      ? "Pins show the rent each: green up to £1,000, amber up to £1,200, red above."
      : `Pins show minutes to ${(workplaces.find((w) => w.id === mode) || {}).name}${mode === "wentworth" ? " by car" : " by public transport"}: green up to 40, amber up to 55, red above.`;
    note.textContent = `${n} ${n === 1 ? "home" : "homes"} on the map. ${what} Zoom in to see the numbers.`;
  }
  // The dotted line from the picked home to its station (redrawn when the stations arrive after the pick).
  function walkLine() {
    if (walk) { walk.remove(); walk = null; }
    if (!picked || !pins.has(picked)) return;
    const [m, r] = pins.get(picked), st = r.station && stations.find((s) => s.name === r.station.name);
    if (st) walk = L.polyline([m.getLatLng(), [st.lat, st.lon]], { className: "walkline", weight: 2.5, dashArray: "2 7", lineCap: "round", interactive: false }).addTo(map);
  }
  function select(id) {
    const before = picked; picked = id && pins.has(id) ? id : null;
    walkLine();
    for (const k of [before, picked]) if (k && pins.has(k)) { const [m, r] = pins.get(k); m.setIcon(icon(r)); m.setZIndexOffset(k === picked ? 2000 : opt.standout(r) ? 500 : 0); }
    cardBox.textContent = "";
    if (!picked) { cardBox.append(el("p", "maphint", "Tap a pin to see the home.")); if (opt.onSelect) opt.onSelect(null); return; }
    const [m, r] = pins.get(picked);
    map.panInside(m.getLatLng(), { padding: [70, 50] });
    cardBox.append(opt.card(r));
    if (opt.onSelect) opt.onSelect(r);
    // on a phone the card is under the fold: bring it into view without losing the pin
    requestAnimationFrame(() => cardBox.scrollIntoView({ block: "nearest", behavior: "smooth" }));
  }

  async function build(target) {
    L = await loadLeaflet();
    box = target; box.textContent = "";
    const frame = el("div", "mapframe"), canvas = el("div", "mapcanvas");
    const bar = el("div", "mapbar");
    modeBox = el("select", "mapmode"); modeBox.setAttribute("aria-label", "Pins show");
    const fit = el("button", "mapbtn", "Whole area"); fit.type = "button"; fit.onclick = () => map.fitBounds(L.latLngBounds(AREA), { padding: [10, 10] });
    const lab = el("label", "maplab"); lab.append(el("span", null, "Pins show"), modeBox);
    bar.append(lab, fit); frame.append(canvas, bar);
    note = el("p", "mapnote"); cardBox = el("div", "mapcard");
    box.append(frame, cardBox, note);

    map = L.map(canvas, { zoomControl: false, attributionControl: true, minZoom: 10, maxZoom: 18, zoomSnap: 0.5 });
    L.control.zoom({ position: "bottomright" }).addTo(map);
    map.attributionControl.setPrefix(false);
    const name = BACKGROUNDS[query.get("bg")] ? query.get("bg") : DEFAULT_BG, key = query.get("key") || "";
    let tiles = [];
    const paint = () => {
      const shade = dark() ? "dark" : "light";
      let bg = BACKGROUNDS[name][shade];
      if (bg.key && !key) bg = BACKGROUNDS[DEFAULT_BG][shade];
      tiles.forEach((t) => t.remove());
      const o = { subdomains: bg.sub || "abc", maxZoom: 18, maxNativeZoom: bg.native || 18 };
      tiles = [L.tileLayer(bg.url.replace("{key}", encodeURIComponent(key)), { ...o, attribution: bg.by + "; lines from OpenStreetMap" }).addTo(map)];
      if (bg.labels) tiles.push(L.tileLayer(bg.labels, { ...o, pane: "names" }).addTo(map));  // place names, above the lines
    };
    map.createPane("names").style.zIndex = 355; map.getPane("names").style.pointerEvents = "none";
    paint(); matchMedia("(prefers-color-scheme: dark)").addEventListener("change", paint);
    for (const [n, z] of [["lines", 350], ["area", 360], ["stops", 370]]) map.createPane(n).style.zIndex = z;
    L.polygon(AREA, { pane: "area", className: "maparea", fill: false, weight: 2, dashArray: "6 6", interactive: false }).addTo(map);
    layer = L.layerGroup().addTo(map);
    map.fitBounds(L.latLngBounds(AREA), { padding: [10, 10] });
    map.on("zoomend", () => { canvas.classList.toggle("near", map.getZoom() >= 14); restyle(); });
    map.on("click", () => select(null));
    modeBox.onchange = () => { mode = modeBox.value; restyle(); caption(); };

    // The furniture arrives after the pins; none of it is needed for the map to work.
    getJSON("lines").then((d) => {
      const canvasLines = L.canvas({ pane: "lines", padding: 0.3 });
      for (const l of d.lines || []) L.polyline(l.paths, { renderer: canvasLines, color: l.colour, weight: WEIGHT[l.kind] || 2, opacity: l.kind === "Rail" ? 0.55 : 0.8, interactive: false }).addTo(map);
    }).catch(() => {});
    getJSON("stations").then((d) => {
      stations = d;
      for (const s of d) L.circleMarker([s.lat, s.lon], { pane: "stops", className: "mapstop", radius: 3.5, weight: 1.5 })
        .bindTooltip(s.name, { permanent: true, direction: "right", offset: [6, 0], className: "stopname" }).addTo(map);
      walkLine();
    }).catch(() => {});
    getJSON("workplaces").then((d) => {
      workplaces = d;
      for (const w of d) {
        L.marker([w.lat, w.lon], { icon: L.divIcon({ className: "", html: `<span class="work">${w.name}</span>`, iconSize: [0, 0] }), title: w.full, interactive: false, zIndexOffset: -100 }).addTo(map);
        MODES.push([w.id, `Minutes to ${w.name}`]);
      }
      fill();
    }).catch(fill);
    function fill() { modeBox.textContent = ""; for (const [k, l] of MODES) { const o = el("option", null, l); o.value = k; o.selected = k === mode; modeBox.append(o); } }
    fill();
  }

  let building;
  window.HouseMap = {
    async show(target, list, options) {
      opt = options; homes = list.filter((r) => Array.isArray(r.loc));
      if (!building || box !== target) building = build(target);
      await building;
      map.invalidateSize(); draw();
      // opened from a card in the list: go to that home, close enough to see its street and station
      if (opt.pick && pins.has(opt.pick)) { map.setView(pins.get(opt.pick)[0].getLatLng(), Math.max(map.getZoom(), 14.5), { animate: false }); select(opt.pick); }
      else if (!picked) select(null);
    },
  };
})();
