// The listings are read-only here: only closed homes get a status tag ("no" is set by the scripts: out of area, no sharers).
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
const TABS = [["standouts", "Standouts"], ["active", "Active"], ["wishlist", "Wishlist"], ["gone", "Gone"], ["all", "All"]];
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
// `sqft` is the home's floor area in square feet, read by floor_size.py from the advert or its floorplan; missing
// when neither says. The rent for each square foot a month ("£3.07") is how two homes of different sizes compare.
const perSqft = (r) => r.rent && r.sqft ? r.rent / r.sqft : null;
// "sq ft" on a wide screen, "ft²" on a phone, where the facts line has no room to spare (style.css shows one of the two).
const unit = (before) => { const u = el("span", "unit"); u.append(before || "", el("span", "wide", "sq ft"), el("span", "tight", "ft²")); return u; };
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

// ---- Like, Not for me and comments, shared by the four of us ----
// Kept in a Firebase Realtime Database (the bot Google account's project "four-guys-one-house"), read and written
// straight from the page with no sign-in: anyone with the site's address can change it, which Seb accepted (15 Dec).
//   /v1/picks/<home id>/vote/<name>   { up: true (like) or false (not for me), text: "", at: when }
//   /v1/picks/<home id>/said/<key>    { by: name, text: a comment, at: when }: the home's comments, by anyone, vote or no vote
// Each of us has one vote a home and as many comments as we like. Nothing here hides a home. (Until 20 Dec there
// was also "Remove from the list" for everyone; nobody used it and Seb had it taken out.)
const DB = "https://four-guys-one-house-default-rtdb.europe-west1.firebasedatabase.app/v1";
const REASONS = ["Too expensive", "Far from a station", "Bad commute", "Too small", "No living room", "Too few bathrooms", "Don't like the area", "Looks rough"];
// The four of us. The names are fixed (Seb, 20 Dec): a typed name box let a comment be saved as a person.
const US = ["Jamie", "Luca", "Seb", "Thomas"];
let shared = {};    // the database's /v1, kept up to date by listen()
// This device's name: picked the first time something is pressed, shown at the top of the page, changed there.
// (Kept under a new key on 20 Dec so every device is asked once more: one had been set to the wrong person.)
let me = null;
try { const n = localStorage.getItem("fgoh-who"); me = US.includes(n) ? n : null; } catch {}
let asking = null, draft = null;  // the home whose comments are open under its card, and a comment typed there but not sent yet
// home id -> { vote: {name: {up, text, at}}, said: {key: {by, text, at, pid}}, from: [the pick ids it
// came from] }. A pick whose home was merged into another (its id is gone) follows the advert: "rightmove-123456"
// goes to the home with that link.
let byHome = new Map(), alias = null;
const NONE = { vote: {}, said: {}, from: [] };
const has = (o, k) => !!o && k != null && Object.prototype.hasOwnProperty.call(o, k);  // not `in`: a name could be "constructor"
function index() {
  if (!alias && rows.length) {
    alias = new Map();
    for (const r of rows) for (const u of r.links || []) for (const n of u.match(/\d{5,}/g) || []) alias.set(`${siteKey(u)}-${n}`, r.id);
    for (const r of rows) alias.set(r.id, r.id);
  }
  byHome = new Map();
  for (const [pid, p] of Object.entries(shared.picks || {})) {
    const n = /\d{5,}/.exec(pid), id = alias && (alias.get(pid) || (n && alias.get(`${pid.split("-")[0]}-${n[0]}`)));
    if (!id || !p) continue;
    const h = byHome.get(id) || { vote: {}, said: {}, from: [] };
    Object.assign(h.vote, p.vote); h.from.push(pid);
    for (const [key, c] of Object.entries(p.said || {})) if (c && typeof c === "object") h.said[key] = { ...c, pid };
    byHome.set(id, h);
  }
}
const said = (r) => byHome.get(r.id) || NONE;
// [name, vote] in the order they were cast (only the four of us); the names on one side; my own vote.
const votes = (r) => Object.entries(said(r).vote).filter(([n, v]) => US.includes(n) && v && typeof v.up === "boolean").sort((a, b) => (a[1].at || 0) - (b[1].at || 0));
const names = (r, up) => votes(r).filter(([, v]) => v.up === up).map(([n]) => n);
const mine = (r) => has(said(r).vote, me) ? said(r).vote[me] : null;
// The home's comments, oldest first. One typed with a vote before 20 Dec (the vote's own `text`) counts as that
// person's comment at the time of the vote; it has no key.
const thread = (r) => [
  ...Object.entries(said(r).said).filter(([, c]) => US.includes(c.by) && typeof c.text === "string" && c.text).map(([key, c]) => ({ key, pid: c.pid, by: c.by, text: c.text, at: +c.at || 0 })),
  ...votes(r).filter(([, v]) => typeof v.text === "string" && v.text).map(([by, v]) => ({ key: null, by, text: v.text, at: +v.at || 0 })),
].sort((a, b) => a.at - b.at);
// What a card shows of all this: when it hasn't changed, the card is left alone.
const sig = (r) => JSON.stringify([said(r).vote, said(r).said, me, asking === r.id]);

// One value in the local copy: "/picks/x/want/Seb" -> shared.picks.x.want.Seb (null takes it out).
function setPath(path, value) {
  const keys = path.split("/").filter(Boolean), last = keys.pop();
  if (!last) { shared = value || {}; return; }
  let at = shared;
  for (const k of keys) at = at[k] && typeof at[k] === "object" ? at[k] : (at[k] = {});
  if (value == null) delete at[last]; else at[last] = value;
}
// Change it here at once, then in the database; if that fails, say so and go back to what the database has.
// Writes to one place go one after another, so a quick on-off-on ends the way it was tapped.
const queue = new Map();
function send(path, value, failed) {
  setPath(path, value); changed();
  const go = () => fetch(DB + path.split("/").map(encodeURIComponent).join("/") + ".json", value == null ? { method: "DELETE" } : { method: "PUT", body: JSON.stringify(value) })
    .then((r) => { if (!r.ok) throw new Error(r.status); })
    .catch(() => { toast("Couldn't save that. Check your connection and try again."); if (failed) failed(); reload(); });
  queue.set(path, (queue.get(path) || Promise.resolve()).then(go));
}
function reload() {
  fetch(DB + ".json", { cache: "no-store" }).then((r) => r.json()).then((d) => { shared = d || {}; changed(); }).catch(() => {});
}
// The database sends everything once, then each change as it happens (also other people's, within a second).
function listen() {
  if (!window.EventSource) { reload(); return; }
  const es = new EventSource(DB + ".json");
  const on = (patch) => (e) => {
    const { path, data } = JSON.parse(e.data);
    if (patch) for (const [k, v] of Object.entries(data || {})) setPath(`${path}/${k}`, v); else setPath(path, data);
    changed();
  };
  es.addEventListener("put", on(false)); es.addEventListener("patch", on(true));
  // closed for good, or the database said no: stop, and start again in a while
  const again = () => { es.close(); setTimeout(listen, 60000); };
  es.addEventListener("cancel", again); es.addEventListener("auth_revoked", again);
  es.onerror = () => { if (es.readyState === 2) again(); };
}
// Picks changed. If the same homes are listed in the same order, only the cards that show something new are
// swapped (so photos don't blink and the page doesn't move); otherwise the list is drawn again. Either way the
// keyboard stays where it was: on the same button of the same card, or in the issue box with what was typed.
let focusNext = null;  // [home id, data-act]: where to put the keyboard after the coming redraw
function tabCounts() {
  const keep = filter;
  [...$("tabs").querySelectorAll(".tab")].forEach((b, i) => { filter = TABS[i][0]; b.querySelector(".n").textContent = rows.filter((r) => matches(r)).length; });
  filter = keep;
}
function changed() {
  index();
  if (!rows.length) return;
  const at = document.activeElement, home = at && at.closest && at.closest(".row"), act = at && at.dataset && at.dataset.act;
  const keep = focusNext || (home && act ? [home.dataset.id, act] : null), caret = act === "whytext" ? [at.selectionStart, at.selectionEnd] : null;
  const tab = at && at.classList.contains("tab") ? [...$("tabs").children].indexOf(at) : -1;
  focusNext = null;
  const back = () => {
    if (tab >= 0 && !at.isConnected && $("tabs").children[tab]) $("tabs").children[tab].focus();
    const b = keep && [...document.querySelectorAll(".row")].filter((x) => x.dataset.id === keep[0]).map((x) => x.querySelector(`[data-act="${keep[1]}"]`)).find(Boolean);
    if (!b || b === document.activeElement) return;
    b.focus({ preventScroll: true });
    if (caret && keep[1] === "whytext") b.setSelectionRange(caret[0], caret[1]);
  };
  if (view === "map" && canMap()) { render(); setTimeout(back, 0); return; }  // the map draws its card a moment later
  const all = visible(), items = all.slice(0, shown), have = [...$("list").querySelectorAll(".row")];
  if (!items.length || have.length !== items.length || items.some((r, i) => have[i].dataset.id !== r.id)) render();
  else {
    tabCounts(); renderFilters();
    items.forEach((r, i) => { if (have[i].dataset.sig !== sig(r)) have[i].replaceWith(card(r)); });
    const more = $("list").querySelector(".more"); if (more) more.textContent = `Show more (${all.length - shown} left)`;
  }
  back();
}
// A short message at the foot of the screen; with `undo` it carries an Undo button and stays longer.
function toast(text, undo) {
  // one at a time, except that a plain message never pushes out one still offering Undo
  document.querySelectorAll(".toast").forEach((x) => { if (undo || !x.querySelector(".undo")) x.remove(); });
  const t = el("div", "toast", text); t.setAttribute("role", "status");
  if (undo) { const b = el("button", "undo", "Undo"); b.type = "button"; b.onclick = () => { t.remove(); undo(); }; t.append(b); }
  document.body.append(t); setTimeout(() => t.remove(), undo ? 9000 : 5000);
}
// A mouse and keyboard: the comment box takes the keyboard as the comments open. On a touch screen it doesn't
// (that would raise the on-screen keyboard over the comments someone came to read), until the box is tapped.
const typist = () => !!window.matchMedia && matchMedia("(hover: hover) and (pointer: fine)").matches;
const boxOr = (act) => typist() ? "whytext" : act;
// Bring the open comments into view (they can open below the bottom of the screen).
const reveal = (id) => setTimeout(() => { const w = [...document.querySelectorAll(".row")].filter((x) => x.dataset.id === id).map((x) => x.querySelector(".why")).find(Boolean); if (w) w.scrollIntoView({ block: "nearest" }); }, 0);

// Who is pressing: one of the four, picked from buttons (nothing to type) the first time something is pressed
// on this device, then remembered. The name sits at the top of the page, where a press changes it.
const PERSON = '<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="5.5" r="2.75"/><path d="M2.5 14a5.5 5.5 0 0 1 11 0"/></svg>';
function askWho(then) {
  const d = el("dialog", "who"), list = el("div", "names");
  d.append(el("h2", null, "Who are you?"), el("p", null, "Your likes and comments from this phone or computer are saved under your name. You can change it from the top of the page."));
  for (const n of US) {
    const b = el("button", "chip", n); b.type = "button"; b.setAttribute("aria-pressed", String(n === me));
    b.onclick = () => {
      const was = me;
      me = n; try { localStorage.setItem("fgoh-who", me); } catch {}
      d.close(); whoami(); changed();
      if (was !== me) toast(`You're ${me} here. To change it, press your name at the top of the page.`);
      if (then) then();
    };
    list.append(b);
  }
  const no = el("button", "go plain", "Cancel"), row = el("div", "newname"); no.type = "button"; no.onclick = () => d.close();
  row.append(no); d.append(list, row);
  d.addEventListener("close", () => d.remove());
  // a press outside the box closes it; Enter picks nothing by accident (the keyboard starts on my own name, or on none)
  d.onclick = (e) => { const b = d.getBoundingClientRect(); if (e.target === d && (e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom)) d.close(); };
  d.tabIndex = -1; document.body.append(d); d.showModal();
  (list.querySelector('[aria-pressed="true"]') || d).focus();
}
const withMe = (then) => { if (me) then(); else askWho(then); };
// At the top of the page: whose likes and comments this device saves. Pressing it changes the name.
function whoami() {
  let b = $("me");
  if (!b) {
    const head = document.querySelector("header"); if (!head) return;
    b = el("button", "me"); b.id = "me"; b.type = "button"; b.onclick = () => askWho(); head.prepend(b);
  }
  b.innerHTML = PERSON; b.append(me || "Who are you?"); b.classList.toggle("ask", !me);
  b.title = me ? `Likes and comments from this device are saved as ${me}. Press to change it` : "Pick your name, so the others see whose likes and comments these are";
  b.setAttribute("aria-label", me ? `You are ${me}. Change who you are` : "Who are you? Pick your name");
}

// A vote is written under the home's own id; one left under a merged home's old id is cleared with it.
function setVote(r, value) {
  for (const pid of said(r).from) if (pid !== r.id && has((shared.picks[pid] || {}).vote, me)) send(`/picks/${pid}/vote/${me}`, null);
  send(`/picks/${r.id}/vote/${me}`, value);
}
// A comment gets a key of its own (the time, then a few random letters), so two people writing at once both land.
// If it can't be saved, what was typed goes back in the box.
function say(r, text, at) {
  text = text.replace(/\s+/g, " ").trim().slice(0, 300);
  if (!text) return;
  at = at || Date.now();
  send(`/picks/${r.id}/said/${at}-${Math.random().toString(36).slice(2, 8) || "0"}`, { by: me, text, at },
    () => { if (asking === r.id && !draft) draft = text; });
}
// My vote changes or goes: a comment that was saved on the vote itself (before 20 Dec) is first moved to the
// comments, with its own date, so it is neither lost nor re-dated.
function vote(r, up) {
  const now = mine(r);
  if (now && typeof now.text === "string" && now.text) say(r, now.text, now.at);
  setVote(r, up == null ? null : { up, text: "", at: Date.now() });
}
// Deleting my comment is one press, so it can be undone.
function unsay(r, c) {
  const my = mine(r);
  if (c.key) send(`/picks/${c.pid}/said/${c.key}`, null);
  else if (my) setVote(r, { up: my.up, text: "", at: my.at || Date.now() });
  else return;
  toast("Comment deleted.", () => {
    if (c.key) send(`/picks/${c.pid}/said/${c.key}`, { by: c.by, text: c.text, at: c.at });
    else { const now = mine(r); if (now) setVote(r, { up: now.up, text: c.text, at: now.at || Date.now() }); }
  });
}
// "Google Maps": opens the home there in a new tab, at the advert's map pin (portals often put the pin near the
// house rather than on it), or by its street line when we have no position. On a wide screen it is a button in
// the row with Like and Comment; on a phone, where that row is full, it sits at the end of the "Open on" line.
function googleMaps(r, cls) {
  const full = [r.title, r.area].filter(Boolean).join(", "), a = el("a", cls);
  a.href = "https://www.google.com/maps/search/?api=1&query=" + encodeURIComponent(Array.isArray(r.loc) ? `${r.loc[0]},${r.loc[1]}` : `${full}, London`);
  a.target = "_blank"; a.rel = "noopener";
  a.innerHTML = `<svg viewBox="0 0 16 16" aria-hidden="true">${ICON.pin}</svg>`; a.append(el("span", "word", "Google Maps"), el("span", "arrow", " ↗"));
  a.title = Array.isArray(r.loc) ? "Open in Google Maps, at the advert's map pin (often near the house, not on it)" : "Look this street up in Google Maps";
  a.setAttribute("aria-label", `Open ${r.title} in Google Maps`);
  return a;
}
const ACT = {
  up: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z"/></svg>',
  down: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M17 14V2M9 18.12 10 14H4.17a2 2 0 0 1-1.92-2.56l2.33-8A2 2 0 0 1 6.5 2H20a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-2.76a2 2 0 0 0-1.79 1.11L12 22a3.13 3.13 0 0 1-3-3.88Z"/></svg>',
  talk: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1.1-4.6A8 8 0 1 1 21 12Z"/></svg>',
};
// "Seb", "Seb and Jamie", "Seb, Jamie and Luca".
const listed = (a) => a.length < 3 ? a.join(" and ") : `${a.slice(0, -1).join(", ")} and ${a[a.length - 1]}`;
// The row of buttons along the foot of every card, each saying what it does: Like and Not for me (my one vote:
// pressing the other switches it, pressing mine again takes it back; each shows how many of us pressed it),
// and Comment (opens the comments under the card; anyone can write, vote or no vote). After them on a wide
// screen: who pressed what and the latest comment.
function bar(r) {
  const box = el("div", "bar"), my = mine(r), talk = thread(r).length;
  for (const [kind, up, word] of [["up", true, "Like"], ["down", false, "Not for me"]]) {
    const n = names(r, up).length, on = !!my && my.up === up, b = el("button", "act " + kind); b.type = "button"; b.dataset.act = kind;
    b.innerHTML = ACT[kind]; b.append(el("span", "word", word)); if (n) b.append(el("span", "n", n));
    const label = on ? (up ? "You like it. Press to take that back" : "You said it's not for you. Press to take that back")
      : up ? "Like: puts it on the wishlist" : "Not for me: tells the others you'd rather not";
    b.setAttribute("aria-pressed", String(on)); b.title = label; b.setAttribute("aria-label", `${word}${n ? `, ${n} so far` : ""}. ${label}: ${r.title}`);
    b.onclick = () => withMe(() => {
      const now = mine(r);
      focusNext = [r.id, kind];
      if (now && now.up === up) { vote(r, null); return; }
      const open = !up && asking !== r.id;  // a "not for me" opens the comments: the usual reasons are one tap there
      if (open) { asking = r.id; draft = null; }
      vote(r, up);
      if (open) reveal(r.id);
    });
    box.append(b);
  }
  const c = el("button", "act talk"); c.type = "button"; c.dataset.act = "talk";
  c.innerHTML = ACT.talk; c.append(el("span", "word", "Comment")); if (talk) c.append(el("span", "n", talk));
  c.title = talk ? `Read the ${talk === 1 ? "comment" : `${talk} comments`}, or add one` : "Add a comment or ask the others something";
  c.setAttribute("aria-label", `Comments${talk ? `, ${talk}` : ""}: ${r.title}`); c.setAttribute("aria-expanded", String(asking === r.id));
  c.onclick = () => { const open = asking !== r.id; asking = open ? r.id : null; draft = null; focusNext = [r.id, open ? boxOr("talk") : "talk"]; changed(); if (open) reveal(r.id); };
  box.append(c, googleMaps(r, "gmap inbar"));
  const who = whoLine(r, "inline"); if (who) box.append(who);
  return box;
}
// Who pressed what and the latest comment, in one short line: a heart and the names, a thumb and the names, a
// speech bubble and "Seb: Maybe a busy road?". It is a button: pressing it opens the comments. On wide screens it
// sits in the row of buttons, on phones along the bottom of the photo. Long text is cut with "...".
function whoLine(r, cls) {
  const ups = names(r, true), downs = names(r, false), last = thread(r).pop();
  if (!ups.length && !downs.length && !last) return null;
  const b = el("button", "votes " + cls), act = "votes-" + cls; b.type = "button"; b.dataset.act = act;  // two of these a card, one shown
  for (const [kind, list] of [["up", ups], ["down", downs]]) if (list.length) { const part = el("span", "side " + kind); part.innerHTML = ACT[kind]; part.append(list.join(", ")); b.append(part); }
  if (last) { const part = el("span", "side talk"); part.innerHTML = ACT.talk; part.append(el("b", null, last.by), `: ${last.text}`); b.append(part); }
  const says = [ups.length && `${listed(ups)} like${ups.length === 1 ? "s" : ""} it`, downs.length && `Not for ${listed(downs)}`, last && `${last.by} wrote: ${last.text}`].filter(Boolean).join(". ");
  b.title = `${says}. Show the comments`; b.setAttribute("aria-label", b.title); b.setAttribute("aria-expanded", String(asking === r.id));
  b.onclick = () => { asking = asking === r.id ? null : r.id; draft = null; focusNext = [r.id, act]; changed(); if (asking === r.id) reveal(r.id); };
  return b;
}
const saidOn = (at) => at ? new Date(at).toLocaleDateString("en-GB", { day: "numeric", month: "short" }) : "";
// The comments under a card (one card at a time): who likes it, who doesn't and who hasn't said; every comment
// in order (mine can be deleted); and a box to write one, whether or not I have voted.
function panel(r) {
  const box = el("div", "why"), my = mine(r), all = thread(r);
  const shut = el("button", "shut", "✕"); shut.type = "button"; shut.title = "Close"; shut.setAttribute("aria-label", "Close the comments");
  shut.onclick = () => { asking = null; draft = null; focusNext = [r.id, "talk"]; changed(); };
  box.append(shut);
  box.onkeydown = (e) => { if (e.key === "Escape") { e.stopPropagation(); shut.click(); } };
  const ups = names(r, true), downs = names(r, false), yet = US.filter((n) => !ups.includes(n) && !downs.includes(n));
  const tally = el("p", "tally");
  for (const [kind, list, text] of [["up", ups, `${listed(ups)} like${ups.length === 1 ? "s" : ""} it`], ["down", downs, `Not for ${listed(downs)}`]])
    if (list.length) { const s = el("span", "side " + kind); s.innerHTML = ACT[kind]; s.append(text); tally.append(s); }
  if (yet.length) tally.append(el("span", "side yet", yet.length === US.length ? "Nobody has voted yet" : `Not voted yet: ${[...yet.filter((n) => n === me).map(() => "you"), ...yet.filter((n) => n !== me)].join(", ")}`));
  box.append(tally);
  const list = el("div", "say");
  for (const c of all) {
    const p = el("p", "sayline"), head = el("span", "sayhead");
    head.append(el("b", null, c.by), el("span", "ago", saidOn(c.at)));
    if (c.by === me) {
      const del = el("button", "mini", "Delete"); del.type = "button"; del.setAttribute("aria-label", `Delete my comment: ${c.text}`);
      del.onclick = () => { focusNext = [r.id, boxOr("talk")]; unsay(r, c); };
      head.append(del);
    }
    p.append(head, el("span", "saytext", c.text)); list.append(p);
  }
  if (all.length) box.append(list);
  const form = el("form", "mine"), input = el("input", "whytext"), ok = el("button", "go", "Send");
  const post = (t, from) => withMe(() => { draft = null; focusNext = [r.id, from || "whytext"]; say(r, t); });
  // After a "not for me" with nothing written yet: the usual reasons, one tap each.
  if (my && !my.up && !all.some((c) => c.by === me)) {
    const chips = el("div", "chips"); chips.setAttribute("role", "group"); chips.setAttribute("aria-label", "Why not?");
    for (const reason of REASONS) { const b = el("button", "chip", reason); b.type = "button"; b.onclick = () => post(reason, boxOr("talk")); chips.append(b); }
    form.append(chips);
  }
  input.placeholder = all.length ? "Reply…" : my && !my.up ? "Or say why…" : "Write a comment…";
  input.maxLength = 300; input.value = draft != null ? draft : ""; input.dataset.act = "whytext"; input.enterKeyHint = "send"; input.autocomplete = "off";
  input.setAttribute("aria-label", me ? `Your comment, as ${me}` : "Your comment");
  input.oninput = () => { draft = input.value; };
  form.onsubmit = (e) => { e.preventDefault(); if (!input.value.trim()) { input.focus(); return; } post(input.value); };
  const line = el("div", "whyrow"); line.append(input, ok); form.append(line); box.append(form);
  if (me) {  // the wrong name is put right here too, where it is noticed
    const note = el("p", "saynote", `You're writing as ${me}. `), not = el("button", "mini", "Not you?"); not.type = "button"; not.onclick = () => askWho();
    note.append(not); box.append(note);
  }
  return box;
}
// What the search box looks through for a home: its street line, its area, its nearest station, its postcode
// district and that district's usual name (an advert titled "Glasford Street, London, SW17" is found by "tooting"),
// and the neighbourhoods its map position falls in (PLACES).
// Every word typed has to be there, in any order; capitals, apostrophes and commas don't matter.
const DISTRICT = {
  SW4: "Clapham", SW5: "Earls Court", SW6: "Fulham", SW8: "Battersea Nine Elms", SW9: "Stockwell", SW10: "Chelsea West Brompton",
  SW11: "Battersea", SW12: "Balham", SW13: "Barnes", SW14: "Mortlake East Sheen", SW15: "Putney", SW16: "Streatham", SW17: "Tooting",
  SW18: "Wandsworth", SW19: "Wimbledon", SW20: "Raynes Park", W3: "Acton", W4: "Chiswick", W6: "Hammersmith", W12: "Shepherds Bush",
  W14: "West Kensington", CR4: "Mitcham",
};
// Neighbourhoods by where they are, so a home is found by the name of the place it stands in whatever its advert
// calls it: [name, lat, lon, km from that centre]. Rough circles that overlap on purpose (a home between Tooting
// and Balham is found by both); it only decides what a search finds.
const PLACES = [
  ["Tooting", 51.4300, -0.1650, 1.4], ["Balham", 51.4431, -0.1525, 1.1], ["Clapham", 51.4600, -0.1400, 1.4], ["Battersea", 51.4720, -0.1600, 1.6],
  ["Wandsworth", 51.4580, -0.1910, 1.2], ["Earlsfield", 51.4423, -0.1877, 0.9], ["Southfields", 51.4452, -0.2066, 0.9], ["Putney", 51.4613, -0.2165, 1.3],
  ["Roehampton", 51.4500, -0.2420, 1.2], ["Fulham", 51.4770, -0.2000, 1.5], ["Hammersmith", 51.4927, -0.2248, 1.1], ["Shepherds Bush", 51.5058, -0.2265, 1.1],
  ["Chiswick", 51.4890, -0.2620, 1.5], ["East Acton", 51.5168, -0.2475, 0.9], ["West Kensington", 51.4905, -0.2065, 0.7], ["Barons Court", 51.4905, -0.2139, 0.6],
  ["Earls Court", 51.4914, -0.1934, 0.7], ["Barnes", 51.4670, -0.2420, 1.2], ["Stockwell", 51.4723, -0.1229, 0.8], ["Streatham Hill", 51.4381, -0.1270, 0.8],
  ["Wandsworth Common", 51.4460, -0.1630, 0.8], ["Clapham Junction", 51.4643, -0.1703, 0.8],
];
const near = (loc) => !Array.isArray(loc) ? [] : PLACES.filter(([, lat, lon, km]) =>
  Math.hypot((loc[0] - lat) * 111.2, (loc[1] - lon) * 111.2 * Math.cos(lat * Math.PI / 180)) <= km).map(([name]) => name);
const plain = (t) => t.toLowerCase().replace(/['’]/g, "").replace(/[^a-z0-9£]+/g, " ").trim();
const hay = new WeakMap();
function words(r) {
  if (!hay.has(r)) {
    const text = `${r.title || ""} ${r.area || ""}`, found = text.toUpperCase().match(/\b(?:SW|W|CR)\d{1,2}(?=\b|\s?\d[A-Z]{2}\b)/g) || [];
    hay.set(r, " " + plain([text, r.station ? r.station.name : "", ...found.map((d) => DISTRICT[d] || ""), ...near(r.loc)].join(" ")) + " ");
  }
  return hay.get(r);
}
// A word matches from the start of a word ("toot" finds Tooting; "w6" doesn't find SW6).
const found = (r) => plain(query).split(" ").every((w) => words(r).includes(" " + w));
function matches(r, anyFurnish) {
  if (query && !found(r)) return false;
  // The wishlist is everything any of us likes, whatever the rent and furnishing filters say (they are hidden there).
  if (filter === "wishlist") return names(r, true).length > 0;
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
    biggest: (a, b) => (b.sqft || 0) - (a.sqft || 0) || (a.rent || 9e9) - (b.rent || 9e9),
    value: (a, b) => (perSqft(a) || 9e9) - (perSqft(b) || 9e9) || (a.rent || 9e9) - (b.rent || 9e9),  // homes with no size last
  }[sort] || ((a, b) => 0);
  const list = rows.filter((r) => matches(r)).sort(by);
  // Wishlist: homes still to let before ones that have gone; then most likes first; between equals, fewer "not for me".
  const shut = (r) => +CLOSED.includes(r.status);
  return filter === "wishlist" ? list.sort((a, b) => shut(a) - shut(b) || names(b, true).length - names(a, true).length || names(a, false).length - names(b, false).length) : list;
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
  for (const [k, l] of [["newest", "Newest first"], ["cheapest", "Cheapest first"], ["value", "Lowest £/sq ft"], ["biggest", "Biggest first"]]) {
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
  bar.hidden = filter === "wishlist";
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
  size: '<path d="M2.5 6V2.5H6M10 2.5h3.5V6M13.5 10v3.5H10M6 13.5H2.5V10M2.5 2.5l4 4M13.5 13.5l-4-4"/>',
  train: '<rect x="3.5" y="1.5" width="9" height="10" rx="2"/><path d="M3.5 7.5h9M5.5 14.5l1.5-3M10.5 14.5L9 11.5M6.2 9.6h.01M9.8 9.6h.01"/>',
};
// One fact: its icon, then the value. `strong` is the part to pick out (the count, the minutes); `word` is what
// the icon stands for, for screen readers only ("4 bedrooms,").
function fact(icon, strong, rest, word, cls) {
  const s = el("span", "fact" + (cls ? " " + cls : ""));
  s.innerHTML = `<svg viewBox="0 0 16 16" aria-hidden="true">${ICON[icon]}</svg>`;
  const text = el("span");
  if (strong) text.append(el("b", null, strong));
  if (rest) text.append(strong ? " " : "", ...[].concat(rest));  // text, or elements (a word with a short form for phones)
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

// Every card is the same four lines beside (on a phone: under) a photo frame of one size, then the row of
// buttons (Like, Not for me, Comment, ...), so cards are all the
// same height and each thing is in the same place on every card:
//   1  street                                   earlier rent crossed out (if it changed), rent a month
//   2  beds, baths, size, move-in, furnishing   rent a square foot, rent each
//   3  walk to the station                      labels: Standout, Sharers OK, warnings
//   4  Open on ..., Also on ...                 when it was added
// Nothing wraps: a long street or station is cut with "..." (the full text is its tooltip), and extra adverts
// sit behind "+2".
const FURNISH_SHORT = { furnished: "Furnished", part: "Part furnished", unfurnished: "Unfurnished", either: "Furnished or not" };
const FURNISH_TIGHT = { furnished: "Furnished", part: "Part furn.", unfurnished: "Unfurn.", either: "Either" };  // on a phone
const ALSO = 2;  // up to this many other adverts are all named; with more, one is named and the rest sit behind "+N"

// A street line short enough for one line: "Elms Crescent, London, SW4, SW4 8QE" -> "Elms Crescent, SW4 8QE".
// Drops "London" and a postcode district that the full postcode after it repeats; the tooltip keeps it all.
function shortAddress(t) {
  return t.replace(/\s+/g, " ").replace(/,?\s*\bLondon\b\s*,?\s*/gi, ", ").replace(/\b([A-Z]{1,2}\d{1,2}),? (?=\1 ?\d[A-Z]{2}\b)/g, "")
    .replace(/\s+,/g, ",").replace(/(,\s*)+/g, ", ").replace(/^[, ]+|[, ]+$/g, "");
}

function card(r) {
  const row = el("article", "row" + (CLOSED.includes(r.status) ? " dim" : ""));
  row.dataset.id = r.id; row.dataset.sig = sig(r);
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
  if (r.sqft) {
    const f = fact("size", r.sqft.toLocaleString("en-GB"), unit(), "floor area");
    f.title = `${r.sqft.toLocaleString("en-GB")} sq ft (${Math.round(r.sqft / 10.764)} sq m) of floor, as the advert or its floorplan says`; meta.append(f);
  }
  else if (!CLOSED.includes(r.status)) {  // said plainly, so a card without a size doesn't look broken
    const f = fact("size", "", "No size", "given", "nosize");
    f.title = "None of this home's adverts gives its floor size, or a floorplan that states it"; meta.append(f);
  }
  if (moveIn(r)) {
    const when = moveIn(r).replace(/^Available /, ""), f = fact("date", "", when[0].toUpperCase() + when.slice(1), "move-in");
    f.title = moveIn(r); meta.append(f);
  }
  // Furnishing comes last and is the one fact that gives way: on a full line it is cut with "..." (full text in its tooltip).
  if (FURNISH_SHORT[r.furnished]) {
    const f = fact("sofa", "", [el("span", "wide", FURNISH_SHORT[r.furnished]), el("span", "tight", FURNISH_TIGHT[r.furnished])], "", "furn");
    f.title = FURNISHED[r.furnished]; meta.append(f);
  }
  const pp = el("div", "pp");
  if (perSqft(r)) {  // the rent for each square foot a month: lower is more home for the money
    const v = el("span", "sqft"); v.append(el("b", null, "£" + perSqft(r).toFixed(2)), el("span", "sr", " a month for each square foot,"), unit("/"));
    v.lastChild.setAttribute("aria-hidden", "true");  // the words before it already say it
    v.title = `${gbp(r.rent)} a month for ${r.sqft.toLocaleString("en-GB")} sq ft: £${perSqft(r).toFixed(2)} a square foot`; pp.append(v);
  }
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
  foot.append(googleMaps(r, "gmap inline"), el("span", "brk"));  // phones only (style.css): Google Maps ends the "Open on" line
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
  // On phones the photo's frame also holds the line of who pressed what and the latest comment.
  const pic = el("div", "pic"), onPic = whoLine(r, "onpic");
  pic.append(shot); if (onPic) pic.append(onPic);
  row.append(pic, body, bar(r));
  if (notes) row.append(notes);
  if (asking === r.id) row.append(panel(r));
  return row;
}

// List or map: the same tab, filters and search decide which homes are shown either way. The switch sits beside
// the search box; "#map" in the address opens straight on the map. (map.js draws it; a browser still holding a
// page from before the map existed has no place for it and just keeps the list.)
let view = location.hash === "#map" ? "map" : "list";
let showOnMap = null;  // a home to open the map on (its station line was pressed in the list)
const canMap = () => !!(window.HouseMap && $("mapview") && $("viewbox"));
function renderView() {
  const sorter = $("sortbox"); if (sorter) sorter.hidden = filter === "wishlist";  // the wishlist has its own order
  if (!canMap()) return;
  const box = $("viewbox"); box.textContent = "";
  for (const [k, label] of [["list", "List"], ["map", "Map"]]) {
    const b = el("button", "viewbtn", label); b.type = "button"; b.setAttribute("aria-pressed", String(view === k));
    b.onclick = () => { view = k; history.replaceState(null, "", k === "map" ? "#map" : location.pathname + location.search); render(); };
    box.append(b);
  }
  $("sortbox").hidden = view === "map" || filter === "wishlist";  // the order of a list means nothing on a map; the wishlist has its own order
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
    const e = el("div", "empty");
    if (filter === "wishlist" && !query) e.append(el("strong", null, "Nothing on the wishlist yet"), "Press Like on a home to add it.");
    else e.append(el("strong", null, "Nothing here"), "Try another filter or search.");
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
    index(); whoami();
    const latest = rows.reduce((m, r) => (r.added > m ? r.added : m), "");
    $("foot").textContent = `${rows.length} homes tracked. Latest addition ${latest}. Rent is the advertised monthly total; per person is split four ways. Always check the listing itself.`;
    render();
  })
  .then(() => { try { listen(); } catch {} })
  .catch(() => {
    $("list").innerHTML = '<div class="empty"><strong>Couldn\'t load the listings</strong>Reload the page to try again.</div>';
  });
