// The listings are read-only here: only closed homes get a status tag ("no" is set by the scripts: out of area, no sharers).
const STATUS = { no: "Ruled out", gone: "Gone / let" };
const CLOSED = ["no", "gone"];
const TARGET_PP = 1000, MAX_PP = 1200, PEOPLE = 4, PAGE = 60;
// A standout: live, about £4,000 (up to £4,100), 4+ beds, short walk to a station, sharers not ruled out.
// Baths don't count (Seb's choice, 10 Nov): alert emails rarely give them. Also: checked in the last few
// days, no advert let or taken down, not flagged unverified, not a placeholder row.
const STANDOUT = { rent: 4100, beds: 4, walk: 10, checked: 3 };
const standout = (r) => !CLOSED.includes(r.status) && !out(r) && !r.off_market && r.rent && r.rent <= STANDOUT.rent && r.beds >= STANDOUT.beds &&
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

// ---- Wishlist and issues, shared by the four of us ----
// Kept in a Firebase Realtime Database (the bot Google account's project "four-guys-one-house"), read and written
// straight from the page with no sign-in: anyone with the site's address can change it, which Seb accepted (15 Dec).
//   /v1/picks/<home id>/want/<name>   the time <name> put the home on the wishlist
//   /v1/picks/<home id>/issue/<name>  what <name> doesn't like about it
//   /v1/people/<name>                 true: the names offered by "Who are you?"
// A home two of us have an issue with (OUT) leaves Active, Standouts and the map; it stays under All, and on the
// wishlist if someone wants it, marked "Ruled out". Taking an issue back brings it back.
const DB = "https://four-guys-one-house-default-rtdb.europe-west1.firebasedatabase.app/v1";
const OUT = 2;
const REASONS = ["Too expensive", "Far from a station", "Bad commute", "Too small", "No living room", "Too few bathrooms", "Don't like the area", "Looks rough"];
let shared = {};    // the database's /v1, kept up to date by listen()
let me = null;      // this device's name, asked the first time a heart or thumb is pressed
try { me = localStorage.getItem("fgoh-me") || null; } catch {}
let asking = null, draft = "";  // the home whose "What's the issue?" form is open, and what has been typed in it
// home id -> { want: {name: time}, issue: {name: text}, from: [the pick ids it came from] }. A pick whose home
// was merged into another (its id is gone) follows the advert: "rightmove-123456" goes to the home with that link.
let byHome = new Map(), alias = null;
const NONE = { want: {}, issue: {}, from: [] };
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
    const h = byHome.get(id) || { want: {}, issue: {}, from: [] };
    Object.assign(h.want, p.want); Object.assign(h.issue, p.issue); h.from.push(pid); byHome.set(id, h);
  }
}
const said = (r) => byHome.get(r.id) || NONE;
const wants = (r) => Object.entries(said(r).want).sort((a, b) => a[1] - b[1]).map(([n]) => n);  // names, first to want it first
const issues = (r) => Object.entries(said(r).issue).sort((a, b) => a[0].localeCompare(b[0]));    // [name, what]
const out = (r) => issues(r).length >= OUT;
// What a card shows of all this: when it hasn't changed, the card is left alone.
const sig = (r) => JSON.stringify([said(r).want, said(r).issue, me, asking === r.id]);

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
function send(path, value) {
  setPath(path, value); changed();
  const go = () => fetch(DB + path.split("/").map(encodeURIComponent).join("/") + ".json", value == null ? { method: "DELETE" } : { method: "PUT", body: JSON.stringify(value) })
    .then((r) => { if (!r.ok) throw new Error(r.status); })
    .catch(() => { toast("Couldn't save that. Check your connection and try again."); reload(); });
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
function toast(text) {
  const t = el("div", "toast", text); t.setAttribute("role", "status");
  document.body.append(t); setTimeout(() => t.remove(), 5000);
}

// Who is pressing: asked once per device, then remembered. Names already in use are offered as buttons.
// A name is a key in the database: none of the characters it forbids, 20 at most, and not a word JavaScript
// objects already own ("constructor").
const cleanName = (s) => { const n = s.replace(/[.$#\[\]\/\u0000-\u001f]/g, "").replace(/\s+/g, " ").trim().slice(0, 20).trim(); return n in {} ? "" : n; };
function everyone() {
  const names = new Set(Object.keys(shared.people || {}));
  for (const p of Object.values(shared.picks || {})) for (const n of [...Object.keys(p.want || {}), ...Object.keys(p.issue || {})]) names.add(n);
  return [...names].filter((n) => cleanName(n) === n).sort((a, b) => a.localeCompare(b));
}
function askWho(then) {
  const d = el("dialog", "who"), names = everyone();
  const pick = (name) => {
    me = name; try { localStorage.setItem("fgoh-me", me); } catch {}
    d.close(); whoami();
    if (!has(shared.people, me)) send(`/people/${me}`, true); else changed();
    if (then) then();
  };
  d.append(el("h2", null, "Who are you?"), el("p", null, "So the others can see whose pick it is. Asked once on this phone or computer."));
  if (names.length) {
    const list = el("div", "names");
    for (const n of names) { const b = el("button", "chip", n); b.type = "button"; b.onclick = () => pick(n); list.append(b); }
    d.append(list);
  }
  const form = el("form", "newname"), box = el("input"), go = el("button", "go", "That's me");
  box.placeholder = names.length ? "Not listed? Your first name" : "Your first name"; box.maxLength = 20; box.setAttribute("aria-label", "Your first name"); box.autocomplete = "given-name";
  form.onsubmit = (e) => { e.preventDefault(); const n = cleanName(box.value); if (!n) { box.focus(); return; } pick(names.find((x) => x.toLowerCase() === n.toLowerCase()) || n); };
  form.append(box, go);
  const no = el("button", "mini", "Cancel"); no.type = "button"; no.onclick = () => d.close();
  d.append(form, no);
  d.addEventListener("close", () => d.remove());
  document.body.append(d); d.showModal();
}
const withMe = (then) => { if (me) then(); else askWho(then); };
// Under the page's foot: whose picks this device saves, and a way to change it.
function whoami() {
  let p = $("whoami");
  if (!p) { p = el("p", "foot"); p.id = "whoami"; $("foot").after(p); }
  p.textContent = "";
  if (!me) return;
  const b = el("button", "mini", "Not you?"); b.type = "button"; b.onclick = () => askWho();
  p.append(`On this device, wishlist picks and issues are saved as ${me}. `, b);
}

// A pick is written under the home's own id; one left under a merged home's old id is cleared with it.
function setPick(r, kind, value) {
  for (const pid of said(r).from) if (pid !== r.id && has((shared.picks[pid] || {})[kind], me)) send(`/picks/${pid}/${kind}/${me}`, null);
  send(`/picks/${r.id}/${kind}/${me}`, value);
}
const ACT = {
  want: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z"/></svg>',
  issue: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M17 14V2M9 18.12 10 14H4.17a2 2 0 0 1-1.92-2.56l2.33-8A2 2 0 0 1 6.5 2H20a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-2.76a2 2 0 0 0-1.79 1.11L12 22a3.13 3.13 0 0 1-3-3.88Z"/></svg>',
};
// The two buttons on a card's photo: a heart (wishlist) and a thumbs-down (an issue). Each is on when it is mine.
function actions(r) {
  const box = el("div", "acts");
  const button = (kind, label, press) => {
    const on = has(said(r)[kind], me), b = el("button", "act " + kind); b.type = "button"; b.dataset.act = kind;
    b.innerHTML = ACT[kind]; b.setAttribute("aria-pressed", String(on)); b.title = label(on); b.setAttribute("aria-label", `${label(on)}: ${r.title}`);
    b.onclick = () => withMe(() => { focusNext = [r.id, kind]; press(has(said(r)[kind], me)); }); box.append(b);
    return b;
  };
  button("want", (on) => on ? "Take off the wishlist" : "Add to the wishlist", (on) => setPick(r, "want", on ? null : Date.now()));
  const thumb = button("issue", (on) => on ? "Take back my issue" : "I have an issue with this one", (on) => {
    if (on) { setPick(r, "issue", null); return; }
    asking = asking === r.id ? null : r.id; draft = "";  // opens (or closes) the form under the card
    if (asking) focusNext = [r.id, "reason"];
    changed();
  });
  if (!has(said(r).issue, me)) thumb.setAttribute("aria-expanded", String(asking === r.id));
  return box;
}
// Under a card that someone has picked: who wants it, and who has what issue with it. Nothing otherwise.
function saying(r) {
  const w = wants(r), iss = issues(r);
  if (!w.length && !iss.length) return null;
  const box = el("div", "say"), mine = iss.some(([n]) => n === me);
  const line = (kind, ...kids) => { const p = el("p", "sayline " + kind); p.innerHTML = ACT[kind]; const t = el("span"); t.append(...kids); p.append(t); box.append(p); return t; };
  const mini = (text, press) => { const b = el("button", "mini", text); b.type = "button"; b.onclick = press; return b; };
  if (w.length) line("want", "Wanted by ", el("b", null, w.join(", ")));
  for (const [name, what] of iss) {
    const t = line("issue", el("b", null, name), `: ${what} `);
    if (name === me) t.append(mini("Take back", () => { focusNext = [r.id, "issue"]; setPick(r, "issue", null); }));
    else if (!mine) t.append(mini("Agree", () => withMe(() => { if (!has(said(r).issue, me)) { focusNext = [r.id, "issue"]; setPick(r, "issue", what); } })));
  }
  if (iss.length) box.append(el("p", "saynote", out(r) ? `Off Active and Standouts: ${iss.length} of us have an issue with it.`
    : `Comes off Active if ${OUT - iss.length === 1 ? "one more of us has" : (OUT - iss.length) + " more of us have"} an issue.`));
  return box;
}
// "What's the issue?": one tap on a usual reason saves it; anything else can be typed.
function whyForm(r) {
  const form = el("form", "why"), chips = el("div", "chips"), box = el("input", "whytext"), text = el("div", "whyrow");
  const save = (t) => { t = t.replace(/\s+/g, " ").trim().slice(0, 120); if (!t) { box.focus(); return; } asking = null; draft = ""; focusNext = [r.id, "issue"]; setPick(r, "issue", t); };
  for (const reason of REASONS) { const b = el("button", "chip", reason); b.type = "button"; b.onclick = () => save(reason); chips.append(b); }
  chips.firstChild.dataset.act = "reason";  // the keyboard lands here when the form opens
  box.placeholder = "Something else"; box.maxLength = 120; box.value = draft; box.setAttribute("aria-label", "Something else"); box.dataset.act = "whytext";
  box.oninput = () => { draft = box.value; };
  const ok = el("button", "go", "Save"), no = el("button", "mini", "Cancel"); no.type = "button";
  no.onclick = () => { asking = null; draft = ""; focusNext = [r.id, "issue"]; changed(); };
  form.onsubmit = (e) => { e.preventDefault(); save(box.value); };
  text.append(box, ok, no);
  form.append(el("strong", null, "What's the issue?"), chips, text);
  return form;
}

function matches(r, anyFurnish) {
  if (query && !`${r.title} ${r.area}`.toLowerCase().includes(query)) return false;
  // The wishlist is everything any of us wants, whatever the rent and furnishing filters say (they are hidden there).
  if (filter === "wishlist") return wants(r).length > 0;
  if (!rentOk(r) || !(anyFurnish || furnishOk(r))) return false;
  const open = !CLOSED.includes(r.status) && r.sharers !== "no" && !out(r);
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
  const list = rows.filter((r) => matches(r)).sort(by);
  // Wishlist: the homes most of us want come first.
  return filter === "wishlist" ? list.sort((a, b) => wants(b).length - wants(a).length) : list;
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
  const row = el("article", "row" + (CLOSED.includes(r.status) ? " dim" : out(r) ? " out" : ""));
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
  else if (out(r)) tags.append(el("span", "tag status", "Ruled out"));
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
  row.append(shot, body, actions(r));
  if (notes) row.append(notes);
  const say = saying(r), why = asking === r.id && whyForm(r);
  if (say) row.append(say);
  if (why) row.append(why);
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
    const e = el("div", "empty");
    if (filter === "wishlist" && !query) e.append(el("strong", null, "Nothing on the wishlist yet"), "Tap the heart on a home's photo to add it.");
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
