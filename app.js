// Read-only site: only closed homes get a status tag ("no" is set by the scripts: out of area, no sharers).
const STATUS = { no: "Ruled out", gone: "Gone / let" };
const CLOSED = ["no", "gone"];
const TARGET_PP = 1000, MAX_PP = 1200, PEOPLE = 4, PAGE = 60;
// A standout: live, about £4,000 (up to £4,100), 4+ beds, short walk to a station, sharers not ruled out.
// Baths don't count (Seb's choice, 10 Nov): alert emails rarely give them. Also: checked in the last few
// days, no advert let or taken down, not flagged unverified, not a placeholder row.
const STANDOUT = { rent: 4100, beds: 4, walk: 10, checked: 3 };
const standout = (r) => !CLOSED.includes(r.status) && !r.off_market && r.rent && r.rent <= STANDOUT.rent && r.beds >= STANDOUT.beds &&
  r.station && r.station.walk <= STANDOUT.walk && r.sharers !== "no" &&
  daysAgo(r.checked) <= STANDOUT.checked && !(r.notes || []).some((t) => /unverified/i.test(t)) &&
  !placeholder(r) && !/^unverified geography$/i.test(r.title || "");
// Rows made from an alert email before the advert has been read, e.g. "Zoopla listing 74416902".
const placeholder = (r) => /^[a-z]+ listing \d+$/i.test(r.title || "");
const SITE = {
  rightmove: "Rightmove", zoopla: "Zoopla", openrent: "OpenRent", onthemarket: "OnTheMarket",
  foxtons: "Foxtons", jacksonsestateagents: "Jacksons", dexters: "Dexters", kfh: "KFH", hamptons: "Hamptons",
  grovesresidential: "Groves", cound: "Cound", marshandparsons: "Marsh & Parsons", hawesandco: "Hawes & Co",
  savills: "Savills", knightfrank: "Knight Frank", chestertons: "Chestertons", winkworth: "Winkworth",
  johndwood: "John D Wood", barnardmarcus: "Barnard Marcus", douglasandgordon: "Douglas & Gordon",
  robertholmes: "Robert Holmes", jorgensenturner: "Jorgensen Turner", jamesanderson: "James Anderson", andrewsonline: "Andrews", bairstoweves: "Bairstow Eves",
  ramptonbaseley: "Rampton Baseley", goodfellows: "Goodfellows",
};
const $ = (id) => document.getElementById(id);

let rows = [];
// Every visit opens on Active (Seb, 5 Dec): the tab picked last time isn't remembered.
let filter = "active", sort = "newest", query = "", shown = PAGE;
// `furnished` is read from the adverts by check_live.py: "furnished", "part", "unfurnished", "either" (landlord
// will do both) or missing when no advert says.
const FURNISHED = { furnished: "Furnished", part: "Part furnished", unfurnished: "Unfurnished", either: "Furnished or unfurnished" };
// The filters under the tabs. They apply on every tab, on top of the tab's own rule.
// Rent is a slider for the most we'd pay a month, in £50 steps from RENT.min; all the way right (RENT.max, the
// top of what we track) means no limit. Furnishing is a set of chips: pick any number, none means all.
// A home the landlord will let either way counts as both furnished and unfurnished; one whose adverts don't say
// is "unknown", its own chip, so nobody has to guess which way we filed it.
const RENT = { min: 3000, max: 5000, step: 50 };
const FURNISH = [["furnished", "Furnished"], ["part", "Part furnished"], ["unfurnished", "Unfurnished"], ["unknown", "Unknown"]];
const furnishKinds = (r) => r.furnished === "either" ? ["furnished", "unfurnished"] : [FURNISHED[r.furnished] ? r.furnished : "unknown"];
// Until someone picks otherwise: everything that is or might be furnished (Seb, 2 Dec). "Clear filters" shows all.
const picked = { rent: null, furnish: ["furnished", "part", "unknown"] };
const rentOk = (r) => !picked.rent || (r.rent && r.rent <= picked.rent);
const furnishOk = (r) => !picked.furnish.length || furnishKinds(r).some((k) => picked.furnish.includes(k));
const TABS = [["standouts", "Standouts"], ["active", "Active"], ["gone", "Gone"], ["all", "All"]];
try {
  sort = localStorage.getItem("fgoh-sort") || sort;
  Object.assign(picked, JSON.parse(localStorage.getItem("fgoh-picked2") || "{}"));
} catch {}
picked.rent = +picked.rent >= RENT.min && +picked.rent < RENT.max ? +picked.rent : null;
picked.furnish = (Array.isArray(picked.furnish) ? picked.furnish : []).filter((k) => FURNISH.some(([f]) => f === k));
const filtered = () => !!picked.rent || picked.furnish.length > 0;
function save() {
  shown = PAGE;
  try { localStorage.setItem("fgoh-picked2", JSON.stringify(picked)); } catch {}
  render();
}

const gbp = (n) => "£" + Math.round(n).toLocaleString("en-GB");
// Only https links are shown; anything else (javascript:, http:, junk) is dropped.
const safe = (u) => { try { return new URL(u).protocol === "https:" ? u : null; } catch { return null; } };
// Site key from a URL's hostname: "search.savills.com" -> "savills", "www.rightmove.co.uk" -> "rightmove".
function siteKey(url) {
  try { const parts = new URL(url).hostname.replace(/^www\./, "").split("."); return parts.find((p) => SITE[p]) || parts[0]; } catch { return ""; }
}
const site = (url) => SITE[siteKey(url)] || siteKey(url) || "listing";
const siteName = (key) => SITE[key] || key;
// YYYY-MM-DD as a local date (new Date("2026-10-27") would be UTC midnight).
function localDate(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || "");
  return m ? new Date(+m[1], m[2] - 1, +m[3]) : null;
}
function daysAgo(iso) {
  const d = localDate(iso), now = new Date();
  return d ? Math.round((new Date(now.getFullYear(), now.getMonth(), now.getDate()) - d) / 864e5) : Infinity;
}
const day = (iso) => { const d = localDate(iso); return d ? d.toLocaleDateString("en-GB", { day: "numeric", month: "short" }) : iso; };
// "31 Oct, 14:55" from added_at (UTC, shown in UK time), else just the day from added.
function added(r) {
  const t = r.added_at && new Date(r.added_at.replace(/Z$/, ":00Z"));
  if (!t || isNaN(t)) return day(r.added);
  const o = { timeZone: "Europe/London" };
  return `${t.toLocaleDateString("en-GB", { ...o, day: "numeric", month: "short" })}, ${t.toLocaleTimeString("en-GB", { ...o, hour: "2-digit", minute: "2-digit" })}`;
}
// Price entries from a real site, oldest first ("" and "search" carry no site).
const priced = (r) => (r.prices || []).filter((x) => x[2] && x[2] !== "search");
// Each site's price entries, oldest first.
function bySite(r) {
  const m = new Map();
  for (const x of priced(r)) { if (!m.has(x[2])) m.set(x[2], []); m.get(x[2]).push(x); }
  return m;
}
// Sites whose latest price is the current rent.
const atRent = (r) => [...bySite(r)].filter(([, h]) => h[h.length - 1][1] === r.rent).map(([s]) => s);
// The highest earlier price on any site now asking the current rent, or null. Up to £4 more is a weekly
// price converted back slightly off (JITTER in ingest_alerts.py), not a real cut.
function previous(r) {
  const was = atRent(r).flatMap((s) => bySite(r).get(s).map((x) => x[1])).filter((p) => p > r.rent + 4);
  return was.length ? Math.max(...was) : null;
}
// Sites the live check found let or taken down: "Let agreed on Foxtons, still live on OnTheMarket" -> Foxtons.
function deadSites(r) {
  const m = r.off_market && /on (.+?)(,|$)/.exec(r.off_market.why || "");
  return m ? [m[1].toLowerCase()] : [];  // a shown name ("Foxtons") or a raw site key ("marshandparsons")
}
function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }

function matches(r, anyFurnish) {
  if (query && !`${r.title} ${r.area}`.toLowerCase().includes(query)) return false;
  if (!rentOk(r) || !(anyFurnish || furnishOk(r))) return false;
  const open = !CLOSED.includes(r.status) && r.sharers !== "no";
  if (filter === "active") return open;
  if (filter === "standouts") return standout(r);
  if (filter === "all") return true;
  return r.status === filter;
}

function visible() {
  const by = {
    newest: (a, b) => (b.added_at || b.added || "").localeCompare(a.added_at || a.added || ""),
    cheapest: (a, b) => (a.rent || 9e9) - (b.rent || 9e9),
  }[sort];
  return rows.filter((r) => matches(r)).sort(by);
}

function renderTabs() {
  const count = (f) => { const keep = filter; filter = f; const n = rows.filter((r) => matches(r)).length; filter = keep; return n; };
  const tabs = TABS;
  const bar = $("tabs"); bar.textContent = "";
  for (const [k, label] of tabs) {
    const b = el("button", "tab", label); b.type = "button"; b.setAttribute("aria-pressed", String(filter === k));
    b.append(el("span", "n", count(k)));
    b.onclick = () => { filter = k; shown = PAGE; render(); };
    bar.append(b);
  }
  const s = el("select", "sort"); s.setAttribute("aria-label", "Sort");
  for (const [k, l] of [["newest", "Newest first"], ["cheapest", "Cheapest first"]]) {
    const o = el("option", null, l); o.value = k; o.selected = sort === k; s.append(o);
  }
  s.onchange = () => { sort = s.value; try { localStorage.setItem("fgoh-sort", sort); } catch {} render(); };
  // Beside the search box. A browser still holding the page from before that box existed puts it after the tabs.
  const box = $("sortbox"); if (box) { box.textContent = ""; box.append(s); } else bar.append(s);
}

// The rent slider, the furnishing chips (each with how many homes on this tab it would show) and a way to clear
// the lot. The number of homes left is on the tab itself. The slider is made once and kept, so dragging it
// isn't interrupted each time the list redraws.
let rentBox, rentSays;
function renderFilters() {
  const bar = $("filters");
  if (!rentBox) {
    const wrap = el("label", "rent"); rentSays = el("span", "says");
    rentBox = el("input"); rentBox.type = "range"; rentBox.min = RENT.min; rentBox.max = RENT.max; rentBox.step = RENT.step;
    rentBox.value = picked.rent || RENT.max;
    rentBox.oninput = () => { picked.rent = +rentBox.value < RENT.max ? +rentBox.value : null; save(); };
    wrap.append(rentSays, rentBox);
    const chips = el("div", "chips"); chips.id = "chips"; chips.setAttribute("role", "group"); chips.setAttribute("aria-label", "Furnishing");
    const c = el("button", "clear", "✕"); c.id = "clear"; c.type = "button"; c.title = "Clear filters"; c.setAttribute("aria-label", "Clear filters");
    c.onclick = () => { picked.rent = null; picked.furnish = []; rentBox.value = RENT.max; save(); };
    bar.append(wrap, chips, c);
  }
  rentSays.textContent = picked.rent ? `Up to ${gbp(picked.rent)}` : "Any rent";
  rentBox.style.setProperty("--p", `${((picked.rent || RENT.max) - RENT.min) / (RENT.max - RENT.min) * 100}%`);  // the filled part of the track
  rentBox.setAttribute("aria-label", "Most rent a month");
  rentBox.setAttribute("aria-valuetext", picked.rent ? `${gbp(picked.rent)} a month, ${gbp(picked.rent / PEOPLE)} each` : "Any rent");
  rentBox.parentNode.title = picked.rent ? `${gbp(picked.rent / PEOPLE)} each` : "Drag left to set the most you'd pay a month";
  rentBox.parentNode.classList.toggle("on", !!picked.rent);
  const chips = $("chips"); chips.textContent = "";
  const pool = rows.filter((r) => matches(r, true));  // this tab, search and rent, whatever the furnishing
  for (const [k, l] of FURNISH) {
    const on = picked.furnish.includes(k);
    const b = el("button", "chip", l); b.type = "button"; b.setAttribute("aria-pressed", String(on));
    b.append(el("span", "n", pool.filter((r) => furnishKinds(r).includes(k)).length));
    b.onclick = () => { picked.furnish = on ? picked.furnish.filter((x) => x !== k) : [...picked.furnish, k]; save(); };
    chips.append(b);
  }
  $("clear").hidden = !filtered();
}

// "Available now" / "Available 26 Jan" from `available`, which check_live.py reads off the adverts: a date
// (already past means now), "Now", or older free text from a sweep. Nothing when no advert says.
function moveIn(r) {
  const t = (r.available || "").replace(/^(availability date|available( from)?)\s*:?\s*/i, "").trim();
  if (!t || /^ask/i.test(t)) return "";
  if (/^\d{4}-\d\d-\d\d$/.test(t)) return t <= new Date().toISOString().slice(0, 10) ? "Available now" : `Available ${day(t)}`;
  return /^(now|today|immediate)/i.test(t) ? "Available now" : `Available ${t}`;
}

// Small line icons for the facts, drawn in the text's own colour (16px grid, 1.5px strokes).
const ICON = {
  pin: '<path d="M8 14.5s4.5-4.2 4.5-8a4.5 4.5 0 0 0-9 0c0 3.8 4.5 8 4.5 8z"/><circle cx="8" cy="6.5" r="1.6"/>',
  bed: '<path d="M1.5 13V4M1.5 10h13v3M14.5 10V8.5a2 2 0 0 0-2-2H7V10"/><circle cx="4.25" cy="7.4" r="1.25"/>',
  bath: '<path d="M1.5 8.5h13V10a3 3 0 0 1-3 3h-7a3 3 0 0 1-3-3zM3.5 8.5V4a1.5 1.5 0 0 1 3 0M4.5 13l-.6 1.5M11.5 13l.6 1.5"/>',
  sofa: '<path d="M3.5 7.5v-2A1.5 1.5 0 0 1 5 4h6a1.5 1.5 0 0 1 1.5 1.5v2M1.5 9a1.5 1.5 0 0 1 3 0v1.5h7V9a1.5 1.5 0 0 1 3 0v3.5h-13zM3 12.5V14M13 12.5V14"/>',
  date: '<rect x="2" y="3" width="12" height="11" rx="1.5"/><path d="M2 6.5h12M5 1.5v3M11 1.5v3"/>',
  home: '<path d="M2 7.5L8 2.5l6 5M3.5 6.5v7h9v-7M6.5 13.5v-4h3v4"/>',
  clock: '<circle cx="8" cy="8" r="6"/><path d="M8 4.5V8l2.3 1.5"/>',
  train: '<rect x="3.5" y="1.5" width="9" height="10" rx="2"/><path d="M3.5 7.5h9M5.5 14.5l1.5-3M10.5 14.5L9 11.5M6.2 9.6h.01M9.8 9.6h.01"/>',
};
// One fact: its icon, then the value. `strong` is the part to pick out (the count, the minutes); `word` is what
// the icon stands for, for screen readers only ("4 bedrooms,").
function fact(icon, strong, rest, word, cls) {
  const s = el("span", "fact" + (cls ? " " + cls : ""));
  s.innerHTML = `<svg viewBox="0 0 16 16" aria-hidden="true">${ICON[icon]}</svg>`;
  const text = el("span");
  if (strong) text.append(el("b", null, strong));
  if (rest) text.append(strong ? " " + rest : rest);
  text.append(el("span", "sr", (word ? " " + word : "") + ","));
  s.append(text);
  return s;
}
// The photo to show, best first: a larger size of the saved one, the saved one, then any photo an alert email
// carried. Saved http:// addresses are tried as https (the portals serve both).
function photos(r) {
  const out = [];
  for (const u of [r.photo, ...(r.photos_seen || [])]) {
    const s = safe((u || "").replace(/^http:\/\//, "https://"));
    if (!s) continue;
    const big = s.replace(/_max_\d+x\d+(\.\w+)$/, "_max_656x437$1").replace(/(lid\.zoocdn\.com)\/\d+\/\d+\//, "$1/645/430/");
    for (const x of [big, s]) if (!out.includes(x)) out.push(x);
  }
  return out;
}

// Every card is the same four lines beside (on a phone: under) a photo frame of one size, so cards are all the
// same height and each thing is in the same place on every card:
//   1  street                                   earlier rent crossed out (if it changed), rent a month
//   2  beds, baths, furnishing, move-in         rent each
//   3  walk to the station                      labels: Standout, Sharers OK, warnings
//   4  Open on ..., Also on ...                 when it was added
// Nothing wraps: a long street or station is cut with "..." (the full text is its tooltip), and extra adverts
// sit behind "+2".
const FURNISH_SHORT = { furnished: "Furnished", part: "Part furnished", unfurnished: "Unfurnished", either: "Furnished or not" };
const ALSO = 2;  // up to this many other adverts are all named; with more, one is named and the rest sit behind "+N"

// A street line short enough for one line: "Elms Crescent, London, SW4, SW4 8QE" -> "Elms Crescent, SW4 8QE".
// Drops "London" and a postcode district that the full postcode after it repeats; the tooltip keeps it all.
function shortAddress(t) {
  return t.replace(/\s+/g, " ").replace(/,?\s*\bLondon\b\s*,?\s*/gi, ", ").replace(/\b([A-Z]{1,2}\d{1,2}),? (?=\1 ?\d[A-Z]{2}\b)/g, "")
    .replace(/\s+,/g, ",").replace(/(,\s*)+/g, ", ").replace(/^[, ]+|[, ]+$/g, "");
}

function card(r) {
  const row = el("article", "row" + (CLOSED.includes(r.status) ? " dim" : ""));
  const link = (u, cls, text) => { const a = el("a", cls, text); a.href = u; a.target = "_blank"; a.rel = "noopener"; return a; };

  // Open a live advert at the current price: Rightmove or OnTheMarket first (they say when a home is let).
  const links = (r.links || []).map(safe).filter(Boolean);
  const dead = deadSites(r), rank = ["rightmove", "onthemarket"];
  const ok = links.filter((u) => !dead.includes(site(u).toLowerCase()) && !dead.includes(siteKey(u)) && !(r.down || []).includes(u));
  const cur = atRent(r);
  const main = [...ok].sort((a, b) => (cur.includes(siteKey(b)) - cur.includes(siteKey(a))) ||
    ((rank.indexOf(siteKey(a)) + 1 || 9) - (rank.indexOf(siteKey(b)) + 1 || 9)))[0] || safe(r.url) || links[0];
  // Two adverts on one site (a relist) are numbered: "Zoopla 1", "Zoopla 2".
  const total = {}, nth = new Map();
  for (const u of links) { total[site(u)] = (total[site(u)] || 0) + 1; nth.set(u, total[site(u)]); }
  const named = (u) => site(u) + (total[site(u)] > 1 ? ` ${nth.get(u)}` : "");

  // The photo frame is always there, the same size; with no photo it holds a house outline.
  const shot = main ? link(main, "shot", "") : el("div", "shot");
  if (main) shot.setAttribute("aria-label", `Open ${r.title} on ${named(main)}`);
  const empty = () => { shot.classList.add("none"); shot.innerHTML = `<svg viewBox="0 0 16 16" aria-hidden="true">${ICON.home}</svg>`; };
  const pics = photos(r);
  if (pics.length) {
    const img = el("img"); img.alt = ""; img.loading = "lazy"; img.referrerPolicy = "no-referrer";
    // a photo that won't load gives way to the next one
    img.onerror = () => { if (pics.length) img.src = pics.shift(); else { img.remove(); empty(); } };
    img.src = pics.shift(); shot.append(img);
  } else empty();

  const line = (cls, ...kids) => { const d = el("div", "line " + cls); d.append(...kids); return d; };

  // 1. Street (with the area when the street line doesn't already say it) and the rent.
  const full = r.area && !(r.title || "").toLowerCase().includes(r.area.toLowerCase()) ? `${r.title}, ${r.area}` : r.title || "";
  const addr = el("h2", "addr", shortAddress(full)); addr.title = full;
  const rent = el("div", "rentbox");
  // A rent that has changed: the first rent it was listed at, crossed out beside today's (Seb, 5 Dec). Pressing
  // it opens every step, site by site, under the card. Changes under £5 are weekly-rent rounding, not cuts; a
  // home back at its first rent after a cut and a rise shows nothing crossed out.
  const hist = new Map([...bySite(r)].map(([s, h]) => [s, h.filter((x, i) => !i || Math.abs(x[1] - h[i - 1][1]) > 4)]));
  const trail = r.rent ? atRent(r).map((s) => hist.get(s).slice(0, -1).map((x) => x[1])).sort((x, y) => y.length - x.length)[0] || [] : [];
  let notes = null;
  if (trail.length && Math.abs(trail[0] - r.rent) > 4) {
    const old = el("button", "old", gbp(trail[0]));
    old.type = "button"; old.title = "Price history"; old.setAttribute("aria-expanded", "false");
    old.append(el("span", "sr", " first rent, show the price history"));
    notes = el("div", "notes"); notes.hidden = true;
    for (const [where, h] of hist) notes.append(el("p", "history", `${siteName(where)}: ` +
      h.map(([when, rent]) => `${gbp(rent)}${when ? " (" + day(when) + ")" : ""}`).join(" → ")));
    old.onclick = () => { notes.hidden = !notes.hidden; old.setAttribute("aria-expanded", String(!notes.hidden)); };
    rent.append(old);
  }
  rent.append(el("div", "total", r.rent ? gbp(r.rent) : ""));

  // 2. The facts, and the rent each.
  const meta = el("div", "meta");
  if (r.beds) meta.append(fact("bed", r.beds, "", r.beds > 1 ? "bedrooms" : "bedroom"));
  if (r.baths) meta.append(fact("bath", r.baths, "", r.baths > 1 ? "bathrooms" : "bathroom"));
  if (FURNISH_SHORT[r.furnished]) { const f = fact("sofa", "", FURNISH_SHORT[r.furnished]); f.title = FURNISHED[r.furnished]; meta.append(f); }
  if (moveIn(r)) {
    const when = moveIn(r).replace(/^Available /, ""), f = fact("date", "", when[0].toUpperCase() + when.slice(1), "move-in");
    f.title = moveIn(r); meta.append(f);
  }
  const pp = el("div", "pp");
  if (r.rent) {
    const each = r.rent / PEOPLE;
    const e = el("span", "each " + (each <= TARGET_PP ? "good" : each <= MAX_PP ? "warn" : "bad"));
    e.append(el("b", null, gbp(each)), " each"); pp.append(e);
  } else pp.append("Price unknown");

  // 3. The station walk (only the minutes turn green when it's short), and the labels on the right.
  const walk = r.station
    ? fact("train", `${r.station.walk} min`, `walk to ${r.station.name} (${r.station.kind})`, "", "train" + (r.station.walk <= STANDOUT.walk ? " near" : ""))
    : el("span", "fact train");
  if (r.station) walk.title = `${r.station.walk} min walk to ${r.station.name} (${r.station.kind})`;
  // In the list, the station line is also the way to the map: press it to see where this home is.
  if (r.station && Array.isArray(r.loc) && view === "list" && canMap()) {
    const go = () => { view = "map"; showOnMap = r.id; history.replaceState(null, "", "#map"); render(); $("search").scrollIntoView({ block: "start" }); };
    walk.classList.add("tomap"); walk.setAttribute("role", "button"); walk.tabIndex = 0; walk.title += ": show on the map";
    walk.onclick = go; walk.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } };
  }
  const tags = el("div", "tags");
  if (placeholder(r)) tags.append(el("span", "tag pending", "Details pending"));
  if (STATUS[r.status]) tags.append(el("span", "tag status", STATUS[r.status]));
  if (r.off_market) {  // "Taken down on OnTheMarket; Zoopla advert not checked yet" -> the first part, the rest in its tooltip
    const t = el("span", "tag warn", r.off_market.why.split(/[;,]/)[0]);
    t.title = `${r.off_market.why} (${day(r.off_market.checked)})`; tags.append(t);
  }
  if (r.sharers === "no") tags.append(el("span", "tag warn", "No sharers"));
  if (r.sharers === "ok") tags.append(el("span", "tag", "Sharers OK"));
  if (standout(r)) tags.append(el("span", "tag star", "Standout"));

  // 4. The adverts, and when the home reached the list.
  const foot = el("div", "line links");
  if (main) foot.append(link(main, "open", `Open on ${named(main)} ↗`));
  // The other adverts that are still up (one home has 60 dead relists); all of them only if none is known live.
  const others = (ok.length ? ok : links).filter((u) => u !== main), alt = el("span", "alt");
  const also = (list) => { alt.textContent = ""; const lead = el("span", null, "Also"); lead.append(el("span", "word", " on")); alt.append(lead); list.forEach((u) => alt.append(link(u, null, named(u)))); };
  if (others.length) {
    const shown = others.length > ALSO ? 1 : others.length;
    also(others.slice(0, shown));
    if (others.length > shown) {
      const more = el("button", "more-links", `+${others.length - shown}`); more.type = "button";
      more.title = `${others.length - shown} more adverts`; more.setAttribute("aria-label", more.title);
      more.onclick = () => { also(others); row.classList.add("all-links"); };
      alt.append(more);
    }
  }
  foot.append(alt);
  if (r.added) {  // "Added 4 Dec, 18:07"; on a phone a clock stands in for the word, to leave room for the adverts
    const w = el("span", "when"); w.title = `Added ${added(r)}`;
    w.innerHTML = `<svg viewBox="0 0 16 16" aria-hidden="true">${ICON.clock}</svg>`;
    w.append(el("span", "word", "Added "), added(r)); foot.append(w);
  }

  const body = el("div", "body");
  body.append(line("one", addr, rent), line("two", meta, pp), line("three", walk, tags), foot);
  row.append(shot, body);
  if (notes) row.append(notes);
  return row;
}

// List or map: the same tab, filters and search decide which homes are shown either way. The switch sits beside
// the search box; "#map" in the address opens straight on the map. (map.js draws it; a browser still holding a
// page from before the map existed has no place for it and just keeps the list.)
let view = location.hash === "#map" ? "map" : "list";
let showOnMap = null;  // a home to open the map on (its station line was pressed in the list)
const canMap = () => !!(window.HouseMap && $("mapview") && $("viewbox"));
function renderView() {
  if (!canMap()) return;
  const box = $("viewbox"); box.textContent = "";
  for (const [k, label] of [["list", "List"], ["map", "Map"]]) {
    const b = el("button", "viewbtn", label); b.type = "button"; b.setAttribute("aria-pressed", String(view === k));
    b.onclick = () => { view = k; history.replaceState(null, "", k === "map" ? "#map" : location.pathname + location.search); render(); };
    box.append(b);
  }
  $("sortbox").hidden = view === "map";  // the order of a list means nothing on a map
}

function render() {
  renderTabs();
  const list = $("list"); list.textContent = "";
  const items = visible();
  renderFilters();
  renderView();
  const mapOn = view === "map" && canMap();
  list.hidden = mapOn;
  if (canMap()) $("mapview").hidden = !mapOn;
  if (mapOn) {
    const pick = showOnMap; showOnMap = null;
    HouseMap.show($("mapview"), items, { card, standout, pick, target: TARGET_PP, max: MAX_PP, each: (r) => r.rent ? r.rent / PEOPLE : null })
      .catch(() => { $("mapview").innerHTML = '<div class="empty"><strong>Couldn\'t load the map</strong>Check the connection and reload, or switch back to the list.</div>'; });
    return;
  }
  if (!items.length) {
    const e = el("div", "empty"); e.append(el("strong", null, "Nothing here"), "Try another filter or search.");
    list.append(e); return;
  }
  items.slice(0, shown).forEach((r) => list.append(card(r)));
  if (items.length > shown) {
    const more = el("button", "more", `Show more (${items.length - shown} left)`); more.type = "button";
    more.onclick = () => { shown += PAGE; render(); };
    list.append(more);
  }
}

$("search").addEventListener("input", (e) => { query = e.target.value.trim().toLowerCase(); shown = PAGE; render(); });

fetch("data/listings.json", { cache: "no-cache" })
  .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
  .then((data) => {
    rows = data;
    const latest = rows.reduce((m, r) => (r.added > m ? r.added : m), "");
    $("foot").textContent = `${rows.length} homes tracked. Latest addition ${latest}. Rent is the advertised monthly total; per person is split four ways. Always check the listing itself.`;
    render();
  })
  .catch(() => {
    $("list").innerHTML = '<div class="empty"><strong>Couldn\'t load the listings</strong>Reload the page to try again.</div>';
  });
