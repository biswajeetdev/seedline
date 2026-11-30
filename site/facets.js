// Filter state, URL sync, matching, and per-facet counts.

export const TRACKS = ["Founder's Office & Strategy", "Engineering", "AI & ML", "Product", "Design", "Data",
  "Sales & GTM", "Marketing & Growth", "Customer Success", "Operations", "People & Recruiting", "Finance & Legal", "Other"];
export const LEVELS = ["Intern", "Entry", "Mid", "Senior", "Lead"];
export const MODES = ["Remote", "Hybrid", "On-site"];
export const ORIGINS = ["YC", "India ecosystem", "VC-backed", "Funding news", "HN Who is hiring"];
export const SIZES = [["1-10", 1, 10], ["11-50", 11, 50], ["51-150", 51, 150]];
export const FRESH = [["any", "Any time"], ["3", "Last 3 days"], ["7", "Last 7 days"], ["30", "Last 30 days"]];

const SET_KEYS = ["track", "level", "mode", "origin", "size", "cc"];

export function emptyState() {
  return { view: "roles", q: "", track: new Set(), level: new Set(), mode: new Set(), origin: new Set(),
    size: new Set(), cc: new Set(), india: false, global: false, maxYears: 11, unknownYears: true,
    fresh: "any", salary: false, founding: false, sort: "new" };
}

export function originGroup(o) {
  if (o === "YC") return "YC";
  if (o === "Funding news") return "Funding news";
  if (o === "HN Who is hiring") return "HN Who is hiring";
  if (/india|shark|rainmatter|surge|wtfund|founders|pitch/i.test(o)) return "India ecosystem";
  return "VC-backed";
}

export function readURL() {
  const s = emptyState();
  const p = new URLSearchParams(location.search);
  for (const k of SET_KEYS) if (p.get(k)) s[k] = new Set(p.get(k).split("|"));
  s.view = p.get("view") || "roles";
  s.q = p.get("q") || "";
  s.india = p.get("india") === "1";
  s.global = p.get("global") === "1";
  s.salary = p.get("salary") === "1";
  s.founding = p.get("founding") === "1";
  if (p.get("years")) s.maxYears = Math.max(0, Math.min(11, +p.get("years") || 0));
  s.unknownYears = p.get("unknown") !== "0";
  s.fresh = p.get("fresh") || "any";
  s.sort = p.get("sort") || "new";
  return s;
}

export function writeURL(s) {
  const p = new URLSearchParams();
  if (s.view !== "roles") p.set("view", s.view);
  if (s.q) p.set("q", s.q);
  for (const k of SET_KEYS) if (s[k].size) p.set(k, [...s[k]].join("|"));
  if (s.india) p.set("india", "1");
  if (s.global) p.set("global", "1");
  if (s.salary) p.set("salary", "1");
  if (s.founding) p.set("founding", "1");
  if (s.maxYears < 11) p.set("years", s.maxYears);
  if (!s.unknownYears) p.set("unknown", "0");
  if (s.fresh !== "any") p.set("fresh", s.fresh);
  if (s.sort !== "new") p.set("sort", s.sort);
  const qs = p.toString();
  history.replaceState(null, "", qs ? `?${qs}` : location.pathname);
}

export function activeCount(s) {
  let n = SET_KEYS.reduce((a, k) => a + s[k].size, 0);
  n += [s.india, s.global, s.salary, s.founding, s.maxYears < 11, s.fresh !== "any"].filter(Boolean).length;
  return n;
}

// ---------- matching ----------

export function sizeBucket(n) {
  if (!n) return "";
  const b = SIZES.find(([, lo, hi]) => n >= lo && n <= hi);
  return b ? b[0] : "";
}

export function daysAgo(iso, now) {
  if (!iso) return 9999;
  return Math.floor((now - Date.parse(iso)) / 86400000);
}

/** Returns a predicate; `skip` names one facet to ignore (for that facet's own counts). */
export function matcher(s, ctx, skip = "") {
  const terms = s.q.toLowerCase().split(/\s+/).filter(Boolean);
  const fresh = s.fresh === "any" ? null : +s.fresh;
  return (j) => {
    const c = ctx.company(j.c);
    if (terms.length) {
      const hay = j._hay;
      for (const t of terms) if (!hay.includes(t)) return false;
    }
    if (skip !== "track" && s.track.size && !s.track.has(j.tr)) return false;
    if (skip !== "level" && s.level.size && !s.level.has(j.lv)) return false;
    if (skip !== "mode" && s.mode.size && !s.mode.has(j.m)) return false;
    if (skip !== "cc" && s.cc.size && !s.cc.has(j.cc || "Unknown")) return false;
    if (skip !== "origin" && s.origin.size && !j._origins.some((o) => s.origin.has(o))) return false;
    if (skip !== "size" && s.size.size && !s.size.has(sizeBucket(c.team_size))) return false;
    if (s.india && !j.in) return false;
    if (s.global && j.sc !== "Global") return false;
    if (s.salary && !j.sal) return false;
    if (s.founding && !j.f) return false;
    if (s.maxYears < 11) {
      if (j.y == null) { if (!s.unknownYears) return false; } else if (j.y > s.maxYears) return false;
    }
    if (fresh != null && daysAgo(j.fs, ctx.now) > fresh) return false;
    return true;
  };
}

export function facetCounts(jobs, s, ctx) {
  const out = {};
  const tally = (name, fn) => {
    const m = matcher(s, ctx, name);
    const counts = new Map();
    for (const j of jobs) if (m(j)) for (const v of [].concat(fn(j))) counts.set(v, (counts.get(v) || 0) + 1);
    out[name] = counts;
  };
  tally("track", (j) => j.tr);
  tally("level", (j) => j.lv);
  tally("mode", (j) => j.m);
  tally("cc", (j) => j.cc || "Unknown");
  tally("origin", (j) => j._origins);
  tally("size", (j) => sizeBucket(ctx.company(j.c).team_size) || "unknown");
  return out;
}

export function sortJobs(list, how, ctx) {
  const by = {
    new: (a, b) => (b.fs + b.p).localeCompare(a.fs + a.p),
    years: (a, b) => (a.y ?? 99) - (b.y ?? 99) || (b.fs + b.p).localeCompare(a.fs + a.p),
    company: (a, b) => ctx.company(a.c).name.localeCompare(ctx.company(b.c).name),
  }[how] || (() => 0);
  return list.sort(by);
}

// Quick presets: [label, apply(state), isOn(state)]
export const PRESETS = [
  ["Founder's Office & Strategy", (s) => toggleSet(s.track, "Founder's Office & Strategy"), (s) => s.track.has("Founder's Office & Strategy")],
  ["Open to India", (s) => { s.india = !s.india; }, (s) => s.india],
  ["Up to 2 years experience", (s) => { s.maxYears = s.maxYears === 2 ? 11 : 2; }, (s) => s.maxYears === 2],
  ["New this week", (s) => { s.fresh = s.fresh === "7" ? "any" : "7"; }, (s) => s.fresh === "7"],
  ["Remote, worldwide", (s) => { s.global = !s.global; }, (s) => s.global],
  ["Founding roles", (s) => { s.founding = !s.founding; }, (s) => s.founding],
  ["Salary listed", (s) => { s.salary = !s.salary; }, (s) => s.salary],
  ["Internships", (s) => toggleSet(s.level, "Intern"), (s) => s.level.has("Intern")],
];

export function toggleSet(set, v) {
  if (set.has(v)) set.delete(v); else set.add(v);
}
