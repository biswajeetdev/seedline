// Pure HTML builders. Everything user-visible from the data goes through esc().

import { FRESH, LEVELS, MODES, ORIGINS, SIZES, TRACKS, daysAgo, originGroup } from "./facets.js";

const COUNTRY = { US: "United States", IN: "India", GB: "United Kingdom", CA: "Canada", DE: "Germany", FR: "France",
  NL: "Netherlands", IE: "Ireland", ES: "Spain", SG: "Singapore", AU: "Australia", AE: "UAE", BR: "Brazil",
  MX: "Mexico", JP: "Japan", IL: "Israel", CH: "Switzerland", SE: "Sweden", PL: "Poland", PT: "Portugal", Unknown: "Not stated" };
const SRC = { ashby: "Ashby", greenhouse: "Greenhouse", lever: "Lever", workable: "Workable", recruitee: "Recruitee",
  smartrecruiters: "SmartRecruiters", keka: "Keka", hn: "HN Who is hiring" };

export const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
export const countryName = (cc) => COUNTRY[cc] || cc;

export function ago(iso, now) {
  const d = daysAgo(iso, now);
  if (d >= 9999) return "";
  if (d <= 0) return "today";
  if (d === 1) return "1d ago";
  if (d < 30) return `${d}d ago`;
  if (d < 365) return `${Math.floor(d / 30)}mo ago`;
  return `${Math.floor(d / 365)}y ago`;
}

export function logo(c, size = 40) {
  const initials = esc((c.name || "?").replace(/[^A-Za-z0-9 ]/g, "").split(" ").map((w) => w[0]).join("").slice(0, 2).toUpperCase());
  if (c.logo) return `<div class="logo" style="width:${size}px;height:${size}px"><img src="${esc(c.logo)}" alt="" loading="lazy" width="${size}" height="${size}" onerror="this.replaceWith(document.createTextNode('${initials}'))"></div>`;
  return `<div class="logo" style="width:${size}px;height:${size}px" aria-hidden="true">${initials}</div>`;
}

function place(j) {
  if (j.m === "Remote") {
    if (j.sc === "Global") return "Remote, worldwide";
    if (j.sc && j.sc !== "Unclear") return `Remote, ${countryName(j.sc)}`;
    return "Remote, region not stated";
  }
  const loc = j.loc ? j.loc.split(" / ")[0] : countryName(j.cc || "Unknown");
  return j.m === "Hybrid" ? `Hybrid, ${loc}` : loc;
}

export function jobTags(j, isNew) {
  const t = [];
  if (isNew) t.push(`<span class="tag new">New</span>`);
  t.push(`<span class="tag"><i class="ph ph-map-pin"></i>${esc(place(j))}</span>`);
  if (j.in) t.push(`<span class="tag good"><i class="ph ph-check"></i>Open to India</span>`);
  t.push(`<span class="tag">${esc(j.lv)}</span>`);
  if (j.y != null) t.push(`<span class="tag"><i class="ph ph-hourglass-medium"></i>${j.y === 0 ? "No minimum" : `${j.y}+ yrs`}</span>`);
  if (j.sal) t.push(`<span class="tag good"><i class="ph ph-money"></i>${esc(j.sal)}</span>`);
  if (j.f) t.push(`<span class="tag"><i class="ph ph-plant"></i>Founding</span>`);
  return t.join("");
}

export function jobRow(j, c, { saved, isNew, now, i }) {
  const blurb = c.one_liner ? ` <span>${esc(c.one_liner)}</span>` : "";
  const batch = c.batch ? ` (${esc(c.batch.replace("Summer ", "S").replace("Winter ", "W").replace("Spring ", "Sp").replace("Fall ", "F"))})` : "";
  return `<article class="row" data-job="${j.id}" style="--i:${i % 20}">
    ${logo(c)}
    <div class="row-main">
      <h3 class="row-title"><a href="${esc(j.u)}" target="_blank" rel="noopener" data-open="${j.id}">${esc(j.t)}</a></h3>
      <p class="row-co"><b>${esc(c.name)}</b>${batch}${blurb}</p>
      <div class="tags">${jobTags(j, isNew)}</div>
    </div>
    <div class="row-side">
      <button class="save" data-save="${j.id}" aria-pressed="${saved}" aria-label="${saved ? "Remove from saved" : "Save role"}">
        <i class="ph${saved ? "-fill" : ""} ph-bookmark-simple"></i></button>
      <span class="when" title="Posted ${esc(j.p)}">${ago(j.p, now)}</span>
    </div>
  </article>`;
}

// ---------- filter panel ----------

function checks(name, values, counts, selected, label = (v) => v) {
  return values
    .filter((v) => (counts.get(v) || 0) > 0 || selected.has(v))
    .map((v) => `<label class="opt"><input type="checkbox" data-facet="${name}" value="${esc(v)}" ${selected.has(v) ? "checked" : ""}>
      <span>${esc(label(v))}</span><span class="n">${counts.get(v) || 0}</span></label>`).join("");
}

export function facetPanel(s, counts) {
  const countries = [...counts.cc.entries()].sort((a, b) => b[1] - a[1]).slice(0, 12).map(([k]) => k);
  for (const k of s.cc) if (!countries.includes(k)) countries.push(k);
  const years = s.maxYears >= 11 ? "Any" : s.maxYears === 0 ? "None required" : `Up to ${s.maxYears}`;
  return `
  <div class="facet">
    <label class="switch"><span>Open to candidates in India</span><input type="checkbox" data-flag="india" ${s.india ? "checked" : ""}></label>
    <p class="hint">Based in India, or remote with worldwide or APAC hiring.</p>
  </div>
  <div class="facet"><h3>Role track</h3>${checks("track", TRACKS, counts.track, s.track)}</div>
  <div class="facet"><h3>Years of experience asked <output>${years}</output></h3>
    <input type="range" min="0" max="11" step="1" value="${s.maxYears}" data-range="maxYears" aria-label="Maximum years of experience">
    <label class="opt"><input type="checkbox" data-flag="unknownYears" ${s.unknownYears ? "checked" : ""}><span>Include roles that don't say</span></label>
  </div>
  <div class="facet"><h3>Level</h3>${checks("level", LEVELS, counts.level, s.level)}</div>
  <div class="facet"><h3>Work mode</h3>${checks("mode", MODES, counts.mode, s.mode)}
    <label class="opt"><input type="checkbox" data-flag="global" ${s.global ? "checked" : ""}><span>Remote, worldwide only</span></label></div>
  <div class="facet"><h3>Country</h3>${checks("cc", countries, counts.cc, s.cc, countryName)}</div>
  <div class="facet"><h3>First seen</h3>
    <select data-select="fresh" aria-label="First seen">${FRESH.map(([v, l]) => `<option value="${v}" ${s.fresh === v ? "selected" : ""}>${l}</option>`).join("")}</select></div>
  <div class="facet"><h3>Found through</h3>${checks("origin", ORIGINS, counts.origin, s.origin)}</div>
  <div class="facet"><h3>Team size</h3>${checks("size", SIZES.map((x) => x[0]), counts.size, s.size, (v) => `${v} people`)}
    <p class="hint">Team sizes are only shown where YC reports them.</p></div>
  <div class="facet">
    <label class="opt"><input type="checkbox" data-flag="salary" ${s.salary ? "checked" : ""}><span>Salary listed</span></label>
    <label class="opt"><input type="checkbox" data-flag="founding" ${s.founding ? "checked" : ""}><span>Founding roles</span></label>
  </div>`;
}

// ---------- detail ----------

export function detail(j, c, siblings, { saved, now }) {
  const fact = (k, v) => (v ? `<div><dt>${k}</dt><dd>${v}</dd></div>` : "");
  const f = c.funding;
  const funding = f ? `${esc([f.amount, f.round].filter(Boolean).join(" "))}${f.date ? `, ${esc(f.date)}` : ""} <a href="${esc(f.url)}" target="_blank" rel="noopener">(${esc(f.source)})</a>` : "";
  const sib = siblings.slice(0, 8).map((x) => `<li><a href="#" data-detail="${x.id}">${esc(x.t)}</a> <span class="when">${esc(x.loc || x.m)}</span></li>`).join("");
  return `<div class="detail-in">
    <button class="icon-btn close" data-close aria-label="Close"><i class="ph ph-x"></i></button>
    <div class="detail-top">${logo(c, 48)}<div>
      <h2 id="detail-title">${esc(j.t)}</h2>
      <p class="sub">${esc(c.name)}${c.one_liner ? `. ${esc(c.one_liner)}` : ""}</p></div></div>
    <div class="tags">${jobTags(j, false)}</div>
    <dl class="facts">
      ${fact("Location", esc(j.loc || "Not stated"))}
      ${fact("Work mode", esc(j.m) + (j.m === "Remote" ? `, ${esc(j.sc === "Unclear" ? "region not stated" : j.sc === "Global" ? "worldwide" : countryName(j.sc))}` : ""))}
      ${fact("Experience asked", j.y == null ? "Not stated in the listing" : `${j.y}+ years`)}
      ${fact("Track", esc(j.tr))}
      ${fact("Salary", esc(j.sal))}
      ${fact("Team", esc(j.d))}
      ${fact("Posted", `${esc(j.p)} (${ago(j.p, now)})`)}
      ${fact("Listed by", esc(SRC[j.src] || j.src))}
      ${fact("YC batch", esc(c.batch))}
      ${fact("Team size", c.team_size ? `${c.team_size} people` : "")}
      ${fact("Latest round", funding)}
      ${fact("Found through", esc((c.origins || []).map(originGroup).filter((v, i, a) => a.indexOf(v) === i).join(", ")))}
    </dl>
    <div class="actions">
      <a class="primary" href="${esc(j.u)}" target="_blank" rel="noopener">${j.src === "hn" ? "Read the HN post" : "Apply on their site"} <i class="ph ph-arrow-up-right"></i></a>
      <button class="ghost" data-save="${j.id}" aria-pressed="${saved}"><i class="ph${saved ? "-fill" : ""} ph-bookmark-simple"></i>${saved ? "Saved" : "Save"}</button>
      ${c.website ? `<a class="ghost" href="${esc(c.website)}" target="_blank" rel="noopener"><i class="ph ph-globe"></i>Website</a>` : ""}
      ${c.yc_url ? `<a class="ghost" href="${esc(c.yc_url)}" target="_blank" rel="noopener"><i class="ph ph-arrow-square-out"></i>YC profile</a>` : ""}
    </div>
    ${sib ? `<div><h3>More open roles at ${esc(c.name)}</h3><ul class="siblings">${sib}</ul></div>` : ""}
  </div>`;
}

// ---------- other views ----------

export function companyCard(c, i) {
  const f = c.funding;
  return `<article class="card" style="--i:${i % 20}">
    <div class="card-head">${logo(c)}<div><h3>${esc(c.name)}</h3>
      <p>${esc([c.batch, c.team_size ? `${c.team_size} people` : "", f ? [f.amount, f.round].filter(Boolean).join(" ") : ""].filter(Boolean).join(", "))}</p></div></div>
    ${c.one_liner ? `<p>${esc(c.one_liner)}</p>` : ""}
    <button class="link-btn" data-company="${esc(c.id)}">${c.open_roles} open role${c.open_roles === 1 ? "" : "s"}</button>
  </article>`;
}

export function roundRow(r, hiring, i) {
  return `<article class="round" style="--i:${i % 20}">
    <span class="amt">${esc(r.amount || r.round)}</span>
    <div><span class="co">${esc(r.company)}</span> <span class="when">${esc(r.round && r.amount ? r.round : "")}</span>
      <div class="headline"><a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.headline)}</a></div>
      <span class="when">${esc(r.source)}, ${esc(r.date)}</span></div>
    ${hiring ? `<button class="ghost" data-company="${esc(hiring.id)}">${hiring.open_roles} open roles</button>` : `<span class="when">No public job board found</span>`}
  </article>`;
}

export const skeletons = (n = 6) => Array.from({ length: n }, () => `<div class="skeleton"></div>`).join("");

export function empty(icon, title, body, action = "") {
  return `<div class="empty"><i class="ph ph-${icon}"></i><h3>${esc(title)}</h3><p>${esc(body)}</p>${action}</div>`;
}
