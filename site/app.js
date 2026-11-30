import { PRESETS, activeCount, emptyState, facetCounts, matcher, originGroup, readURL, sortJobs, toggleSet, writeURL } from "./facets.js";
import { companyCard, detail, empty, esc, facetPanel, jobRow, roundRow, skeletons } from "./views.js";

const $ = (sel) => document.querySelector(sel);
const PAGE = 40;
const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* private mode: keep in memory */ } },
};

let S = readURL();
let data = null;           // { meta, companies, jobs }
let funding = [];
let byCompany = new Map(); // id -> company
let jobsById = new Map();
let saved = new Set(store.get("seedline:saved", []));
let current = [];          // filtered + sorted list for the active view
let shown = 0;
let now = Date.now();

const ctx = { company: (id) => byCompany.get(id) || { name: id, origins: [] }, get now() { return now; } };

// ---------- load ----------

async function load() {
  $("#list").innerHTML = skeletons();
  try {
    const [radar, rounds] = await Promise.all([
      fetch("data/radar.json").then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }),
      fetch("data/funding.json").then((r) => (r.ok ? r.json() : [])).catch(() => []),
    ]);
    data = radar;
    funding = rounds;
  } catch (err) {
    $("#result-count").textContent = "Couldn't load roles";
    $("#list").innerHTML = empty("cloud-slash", "The data didn't load", "Check your connection and try again. If it keeps failing, the last sync may still be publishing.",
      `<button class="ghost" id="retry"><i class="ph ph-arrow-clockwise"></i>Try again</button>`);
    $("#retry").onclick = load;
    return;
  }
  now = Date.parse(data.meta.synced_at) || Date.now();
  byCompany = new Map(data.companies.map((c) => [c.id, c]));
  for (const j of data.jobs) {
    const c = ctx.company(j.c);
    j._origins = [...new Set((c.origins || []).map(originGroup))];
    j._hay = `${j.t} ${c.name} ${c.one_liner || ""} ${j.loc} ${j.d} ${j.tr} ${c.industry || ""}`.toLowerCase();
    jobsById.set(j.id, j);
  }
  for (const [k, v] of Object.entries(data.meta)) {
    const el = document.querySelector(`[data-stat="${k}"]`);
    if (el) el.textContent = Number(v).toLocaleString("en-US");
  }
  const hrs = Math.max(0, Math.round((Date.now() - now) / 3600000));
  $("#synced").textContent = hrs < 1 ? "Synced just now" : `Synced ${hrs}h ago`;
  $("#q").value = S.q;
  $("#sort").value = S.sort;
  render();
  const open = new URLSearchParams(location.search).get("job");
  if (open && jobsById.has(open)) openDetail(open);
}

// ---------- render ----------

function render() {
  writeURL(S);
  document.querySelectorAll(".tab").forEach((t) => {
    if (t.dataset.view === S.view) t.setAttribute("aria-current", "page"); else t.removeAttribute("aria-current");
  });
  $("#saved-count").textContent = saved.size || "";
  const n = activeCount(S);
  $("#filter-count").textContent = n || "";
  $("#presets").innerHTML = PRESETS.map(([label, , on], i) =>
    `<button class="chip" data-preset="${i}" aria-pressed="${on(S)}">${esc(label)}</button>`).join("");
  if (!data) return;
  $("#facets").innerHTML = facetPanel(S, facetCounts(data.jobs, S, ctx));
  const showFilters = S.view === "roles" || S.view === "saved";
  $("#filters").hidden = !showFilters;
  $("#presets").hidden = S.view !== "roles";
  $("#export").hidden = S.view !== "roles";
  $(".sort").hidden = S.view !== "roles" && S.view !== "saved";
  ({ roles: renderRoles, saved: renderSaved, companies: renderCompanies, funding: renderFunding })[S.view]();
}

function renderRoles() {
  const m = matcher(S, ctx);
  current = sortJobs(data.jobs.filter(m), S.sort, ctx);
  const total = data.jobs.length;
  $("#result-count").innerHTML = current.length === total
    ? `<b>${total.toLocaleString("en-US")}</b> open roles`
    : `<b>${current.length.toLocaleString("en-US")}</b> of ${total.toLocaleString("en-US")} roles match`;
  paint(true, () => empty("magnifying-glass", "No roles match these filters",
    "Try fewer filters, or include roles that don't state years of experience.",
    `<button class="ghost" data-clear><i class="ph ph-x-circle"></i>Clear all filters</button>`));
}

function renderSaved() {
  const m = matcher(S, ctx);
  const ids = [...saved];
  current = ids.map((id) => jobsById.get(id)).filter((j) => j && m(j));
  const gone = ids.filter((id) => !jobsById.has(id)).length;
  $("#result-count").innerHTML = `<b>${current.length}</b> saved role${current.length === 1 ? "" : "s"}` +
    (gone ? `, ${gone} no longer listed` : "");
  paint(true, () => empty("bookmark-simple", "Nothing saved yet",
    "Tap the bookmark on any role to keep it here. Saved roles stay in this browser only."));
}

function renderCompanies() {
  const terms = S.q.toLowerCase().split(/\s+/).filter(Boolean);
  current = data.companies.filter((c) => c.open_roles > 0 &&
    terms.every((t) => `${c.name} ${c.one_liner || ""} ${c.industry || ""}`.toLowerCase().includes(t)))
    .sort((a, b) => b.open_roles - a.open_roles);
  $("#result-count").innerHTML = `<b>${current.length.toLocaleString("en-US")}</b> companies hiring`;
  paint(true, () => empty("buildings", "No companies match", "Try a shorter search."), "grid");
}

function renderFunding() {
  const terms = S.q.toLowerCase().split(/\s+/).filter(Boolean);
  current = funding.filter((r) => terms.every((t) => `${r.company} ${r.headline} ${r.region}`.toLowerCase().includes(t)));
  $("#result-count").innerHTML = `<b>${current.length}</b> recent rounds from ${data.meta.feeds} news feeds`;
  paint(true, () => empty("newspaper", "No rounds match", "Try a shorter search."));
}

function itemHTML(x, i) {
  if (S.view === "companies") return companyCard(x, i);
  if (S.view === "funding") {
    const c = byCompany.get(x.company.toLowerCase().replace(/\(.*?\)/g, "").replace(/[^a-z0-9]/g, ""));
    return roundRow(x, c && c.open_roles ? c : null, i);
  }
  const isNew = (now - Date.parse(x.fs)) / 86400000 <= 3;
  return jobRow(x, ctx.company(x.c), { saved: saved.has(x.id), isNew, now, i });
}

function paint(reset, emptyHTML, cls = "list") {
  const list = $("#list");
  list.className = cls;
  if (reset) { shown = 0; list.innerHTML = ""; }
  if (!current.length) { list.innerHTML = emptyHTML(); return; }
  const next = current.slice(shown, shown + PAGE);
  list.insertAdjacentHTML("beforeend", next.map((x, i) => itemHTML(x, shown + i)).join(""));
  shown += next.length;
}

new IntersectionObserver((entries) => {
  if (entries[0].isIntersecting && data && shown < current.length) paint(false, () => "", $("#list").className);
}, { rootMargin: "600px" }).observe($("#more-sentinel"));

// ---------- detail ----------

function openDetail(id) {
  const j = jobsById.get(id);
  if (!j) return;
  const sib = data.jobs.filter((x) => x.c === j.c && x.id !== j.id);
  const dlg = $("#detail");
  dlg.innerHTML = detail(j, ctx.company(j.c), sib, { saved: saved.has(id), now });
  if (!dlg.open) dlg.showModal();
  const p = new URLSearchParams(location.search);
  p.set("job", id);
  history.replaceState(null, "", `?${p}`);
}
$("#detail").addEventListener("close", () => writeURL(S));
$("#detail").addEventListener("click", (e) => { if (e.target === e.currentTarget) e.currentTarget.close(); });

// ---------- events ----------

function toggleSave(id) {
  toggleSet(saved, id);
  store.set("seedline:saved", [...saved]);
  document.querySelectorAll(`[data-save="${id}"]`).forEach((b) => {
    const on = saved.has(id);
    b.setAttribute("aria-pressed", on);
    const icon = b.querySelector("i");
    icon.className = `ph${on ? "-fill" : ""} ph-bookmark-simple`;
    if (b.classList.contains("save")) b.setAttribute("aria-label", on ? "Remove from saved" : "Save role");
    else b.lastChild.textContent = on ? "Saved" : "Save";
  });
  $("#saved-count").textContent = saved.size || "";
  if (S.view === "saved") render();
}

document.addEventListener("click", (e) => {
  const t = e.target.closest("[data-save],[data-open],[data-detail],[data-close],[data-preset],[data-company],[data-clear],.tab,.row");
  if (!t) return;
  if (t.dataset.save) { e.stopPropagation(); return toggleSave(t.dataset.save); }
  if (t.dataset.open) { e.preventDefault(); return openDetail(t.dataset.open); }
  if (t.dataset.detail) { e.preventDefault(); return openDetail(t.dataset.detail); }
  if (t.hasAttribute("data-close")) return $("#detail").close();
  if (t.dataset.preset) { PRESETS[+t.dataset.preset][1](S); S.view = "roles"; return render(); }
  if (t.dataset.company) {
    const c = byCompany.get(t.dataset.company);
    Object.assign(S, emptyState(), { q: c ? c.name : "", view: "roles" });
    $("#q").value = S.q;
    return render();
  }
  if (t.hasAttribute("data-clear")) return clearAll();
  if (t.classList.contains("tab")) { S.view = t.dataset.view; return render(); }
  if (t.classList.contains("row") && !e.target.closest("a,button")) return openDetail(t.dataset.job);
});

$("#facets").addEventListener("change", (e) => {
  const el = e.target;
  if (el.dataset.facet) toggleSet(S[el.dataset.facet], el.value);
  else if (el.dataset.flag) S[el.dataset.flag] = el.checked;
  else if (el.dataset.select) S[el.dataset.select] = el.value;
  else if (el.dataset.range) S[el.dataset.range] = +el.value;
  render();
});
$("#facets").addEventListener("input", (e) => {
  if (e.target.dataset.range) e.target.closest(".facet").querySelector("output").textContent =
    +e.target.value >= 11 ? "Any" : +e.target.value === 0 ? "None required" : `Up to ${e.target.value}`;
});

let debounce;
$("#q").addEventListener("input", (e) => {
  clearTimeout(debounce);
  debounce = setTimeout(() => { S.q = e.target.value.trim(); render(); }, 120);
});
$("#sort").addEventListener("change", (e) => { S.sort = e.target.value; render(); });

function clearAll() {
  const keep = { view: S.view, sort: S.sort };
  S = Object.assign(emptyState(), keep);
  $("#q").value = "";
  render();
}
$("#clear").onclick = clearAll;

document.addEventListener("keydown", (e) => {
  if (e.key === "/" && !/input|select|textarea/i.test(document.activeElement.tagName)) { e.preventDefault(); $("#q").focus(); }
  if (e.key === "Escape" && document.activeElement === $("#q")) $("#q").blur();
});

const filters = $("#filters");
$("#open-filters").onclick = () => { filters.classList.add("open"); filters.querySelector("input,select")?.focus(); };
$("#close-filters").onclick = $("#apply-filters").onclick = () => filters.classList.remove("open");

$("#theme").onclick = () => {
  const dark = matchMedia("(prefers-color-scheme: dark)").matches;
  const cur = document.documentElement.dataset.theme || (dark ? "dark" : "light");
  const next = cur === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  try { localStorage.setItem("seedline:theme", next); } catch { /* ignore */ }
};

$("#export").onclick = () => {
  const cols = ["Company", "Role", "Track", "Level", "Min years", "Location", "Mode", "India eligible", "Salary", "Posted", "Link"];
  const rows = current.map((j) => [ctx.company(j.c).name, j.t, j.tr, j.lv, j.y ?? "", j.loc, j.m, j.in ? "yes" : "no", j.sal, j.p, j.u]);
  const csv = [cols, ...rows].map((r) => r.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(",")).join("\n");
  const a = Object.assign(document.createElement("a"), {
    href: URL.createObjectURL(new Blob([csv], { type: "text/csv" })), download: `seedline-roles-${new Date().toISOString().slice(0, 10)}.csv`,
  });
  a.click();
  URL.revokeObjectURL(a.href);
};

load();
