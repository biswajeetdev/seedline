"""Run a full sync: gather companies, find their job boards, pull live roles, enrich, and write site/data.

    python -m sync.build                 # full run (time budget from SEEDLINE_BUDGET, default 25 min)
    python -m sync.build --quick         # curated boards + cached boards only, no discovery
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from . import ats as ATS
from .enrich import (classify_level, classify_track, detect_country, extract_salary, india_ok, is_founding,
                     min_years, remote_scope, work_mode)
from .http import OutOfTime, set_budget, time_left
from .sources import funding_news, hn_hiring, yc_companies

ROOT = Path(__file__).resolve().parent.parent
CFG = ROOT / "config" / "sources.json"
STATE = ROOT / "state"
OUT = ROOT / "site" / "data"
SITE_URL = "https://biswajeetdev.github.io/seedline/"
REPROBE_DAYS = 10
WORKERS = 24
TODAY = date.today().isoformat()
REJECTED: dict[str, dict] = {}
BOOTSTRAP = False


def key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\(.*?\)", "", (name or "").lower()))


def _load(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        return default


def _save(path: Path, data: Any, pretty: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1 if pretty else None,
                               separators=None if pretty else (",", ":"), sort_keys=pretty))


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


# ---------- company registry ----------

def gather_companies(cfg: dict[str, Any], quick: bool) -> tuple[dict[str, dict], list[dict]]:
    companies: dict[str, dict] = {}

    def upsert(c: dict[str, Any]) -> dict:
        k = key(c["name"])
        cur = companies.setdefault(k, {"id": k, "name": c["name"], "origins": []})
        for f, v in c.items():
            if v not in (None, "", []) and not cur.get(f):
                cur[f] = v
        if c.get("ecosystem") and c["ecosystem"] not in cur["origins"]:
            cur["origins"].append(c["ecosystem"])
        return cur

    for b in cfg["boards"]:
        upsert({**b, "board": {"ats": b["ats"], "slug": b["slug"]}, "trusted": True})
    for c in cfg["companies"] + cfg.get("watchlist", []):
        upsert({**c, "trusted": True})
    if quick:
        return companies, []
    try:
        yc = yc_companies(cfg["yc"])
        log(f"YC directory: {len(yc)} hiring companies from {cfg['yc']['min_year']}+")
        for c in yc:
            upsert(c)
    except OutOfTime:
        log("YC directory skipped: out of time")
    news = funding_news(cfg["funding_feeds"])
    log(f"Funding news: {len(news)} rounds parsed from {len(cfg['funding_feeds'])} feeds")
    for n in news:
        c = upsert({"name": n["company"], "ecosystem": "Funding news"})
        c.setdefault("funding", {k: n[k] for k in ("amount", "round", "date", "url", "source")})
        c.setdefault("from_news", True)
    return companies, news


def _name_matches(board_name: str, company: str) -> bool:
    a, b = key(board_name), key(company)
    return bool(a and b and (a == b or a.startswith(b) or b.startswith(a)))


def resolve_boards(companies: dict[str, dict], quick: bool) -> None:
    """Fill company['board'] from cache, probing unknown companies while time allows."""
    cache: dict[str, dict] = _load(STATE / "ats_map.json", {})
    stale = (date.today() - timedelta(days=REPROBE_DAYS)).isoformat()
    todo = []
    for k, c in companies.items():
        if c.get("board"):
            continue
        hit = cache.get(k)
        if hit and hit.get("ats"):
            c["board"] = {"ats": hit["ats"], "slug": hit["slug"]}
        elif not quick and (not hit or hit.get("checked", "") < stale):
            todo.append(c)
    log(f"Board discovery: {len(todo)} companies to probe ({len(cache)} cached)")

    def run(c: dict) -> tuple[dict, Any]:
        if time_left() < 300:
            return c, "skip"
        try:
            return c, ATS.probe(c["name"], c.get("website", ""), c.get("yc_slug", ""))
        except OutOfTime:
            return c, "skip"

    found = 0
    with ThreadPoolExecutor(WORKERS) as pool:
        for c, res in pool.map(run, todo):
            if res == "skip":
                continue
            if res and c.get("from_news") and not c.get("yc_slug"):
                ats_name, slug, (board_name, _) = res
                strong = len(key(c["name"])) >= 6 or " " in c["name"]
                if not (_name_matches(board_name, c["name"]) if board_name else strong and slug == key(c["name"])):
                    res = None  # a generic slug probably belongs to a different company
            if res:
                c["board"] = {"ats": res[0], "slug": res[1]}
                found += 1
            cache[c["id"]] = {"ats": res[0] if res else "", "slug": res[1] if res else "", "checked": TODAY}
    log(f"Board discovery: {found} new boards found")
    _save(STATE / "ats_map.json", cache, pretty=True)


# ---------- jobs ----------

def make_job(raw: dict[str, Any], cid: str, src: str, seen: dict[str, str]) -> dict[str, Any] | None:
    title, url = raw.get("title") or "", raw.get("url") or ""
    if not title or not url:
        return None
    text = raw.get("text") or ""
    loc = raw.get("location") or ""
    country = detect_country(loc, raw.get("country") or "")
    mode = work_mode(loc + " " + title, is_remote=raw.get("remote", False), workplace=raw.get("workplace") or "")
    scope = remote_scope(loc + " " + title, mode, country)
    # On the very first sync there is no history, so the posted date stands in for "first seen".
    first = seen.setdefault(url, min(TODAY, raw.get("posted") or TODAY) if BOOTSTRAP else TODAY)
    return {
        "id": hashlib.sha1(url.encode()).hexdigest()[:10], "c": cid, "t": title[:140],
        "tr": classify_track(title), "lv": classify_level(title), "f": int(is_founding(title)),
        "y": min_years(text), "loc": loc[:120], "cc": country, "m": mode, "sc": scope,
        "in": int(india_ok(country, mode, scope)), "sal": extract_salary(text, raw.get("salary") or ""),
        "p": raw.get("posted") or first, "fs": first, "u": url, "src": src, "d": (raw.get("dept") or "")[:60],
    }


def pull_jobs(companies: dict[str, dict], seen: dict[str, str]) -> list[dict]:
    targets = [c for c in companies.values() if c.get("board")]
    log(f"Fetching {len(targets)} job boards")

    def run(c: dict) -> tuple[dict, Any]:
        try:
            return c, ATS.ADAPTERS[c["board"]["ats"]](c["board"]["slug"])
        except OutOfTime:
            return c, None
        except Exception as exc:  # noqa: BLE001 - one broken board must not sink the run
            log(f"  {c['name']}: {exc}")
            return c, None

    jobs = []
    with ThreadPoolExecutor(WORKERS) as pool:
        for c, got in pool.map(run, targets):
            if not got:
                c["open_roles"] = 0
                continue
            board_jobs = [j for j in (make_job(r, c["id"], c["board"]["ats"], seen) for r in got[1]) if j]
            if not c.get("trusted") and len(board_jobs) > max(60, 5 * (c.get("team_size") or 12)):
                # A small startup with hundreds of roles means discovery hit a different company's board.
                log(f"  rejected {c['name']}: {len(board_jobs)} roles on {c['board']['ats']}/{c['board']['slug']}")
                REJECTED[c["id"]] = c["board"]
                del c["board"]
                c["open_roles"] = 0
                continue
            c["open_roles"] = len(board_jobs)
            c["career_url"] = ATS.BOARD_URL[c["board"]["ats"]].format(slug=c["board"]["slug"])
            jobs.extend(board_jobs)
    return jobs


def hn_jobs(cfg: dict, companies: dict[str, dict], seen: dict[str, str]) -> tuple[str, list[dict]]:
    thread, posts = hn_hiring(cfg["hn"])
    out = []
    for p in posts:
        cid = key(p["company"]) or "hn"
        c = companies.setdefault(cid, {"id": cid, "name": p["company"], "origins": []})
        if "HN Who is hiring" not in c["origins"]:
            c["origins"].append("HN Who is hiring")
        c.setdefault("career_url", p["url"])
        j = make_job({"title": p["title"], "location": p["location"], "url": p["url"], "text": p["text"],
                      "posted": p["posted"]}, cid, "hn", seen)
        if j:
            out.append(j)
    log(f"HN: {len(out)} posts from '{thread}'")
    return thread, out


# ---------- output ----------

COMPANY_FIELDS = ("id", "name", "website", "one_liner", "batch", "team_size", "industry", "stage", "backers",
                  "city", "origins", "logo", "yc_url", "career_url", "funding", "open_roles")


def write_outputs(companies: dict[str, dict], jobs: list[dict], news: list[dict], meta: dict) -> None:
    jobs.sort(key=lambda j: (j["fs"], j["p"]), reverse=True)
    used = {j["c"] for j in jobs}
    comp_out = [{f: c[f] for f in COMPANY_FIELDS if c.get(f) not in (None, "", [])}
                for c in companies.values() if c["id"] in used or c.get("funding")]
    _save(OUT / "radar.json", {"meta": meta, "companies": comp_out, "jobs": jobs})
    _save(OUT / "funding.json", news[:400])
    names = {c["id"]: c["name"] for c in companies.values()}
    with open(OUT / "jobs.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Company", "Role", "Track", "Level", "Min years", "Location", "Mode", "Remote scope",
                    "India eligible", "Salary", "Posted", "First seen", "Source", "Link"])
        for j in jobs:
            w.writerow([names.get(j["c"], ""), j["t"], j["tr"], j["lv"], j["y"] if j["y"] is not None else "",
                        j["loc"], j["m"], j["sc"], "yes" if j["in"] else "no", j["sal"], j["p"], j["fs"], j["src"], j["u"]])
    newest = [j for j in jobs if j["fs"] >= (date.today() - timedelta(days=2)).isoformat()][:100]
    items = "".join(
        f"<item><title>{escape(names.get(j['c'], ''))}: {escape(j['t'])}</title><link>{escape(j['u'])}</link>"
        f"<guid>{escape(j['u'])}</guid><description>{escape(j['tr'])}, {escape(j['loc'] or j['m'])}</description></item>"
        for j in newest)
    (OUT / "feed.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>Seedline: new startup roles</title>'
        f"<link>{SITE_URL}</link><description>Roles first seen in the last 48 hours</description>{items}</channel></rss>")


def main(argv: list[str]) -> int:
    quick = "--quick" in argv
    set_budget(float(os.environ.get("SEEDLINE_BUDGET", 1500)))
    cfg = _load(CFG, None)
    global BOOTSTRAP
    seen: dict[str, str] = _load(STATE / "first_seen.json", {})
    BOOTSTRAP = not seen

    companies, news = gather_companies(cfg, quick)
    resolve_boards(companies, quick)
    jobs = pull_jobs(companies, seen)
    thread = ""
    if not quick:
        thread, extra = hn_jobs(cfg, companies, seen)
        jobs.extend(extra)

    uniq: dict[str, dict] = {}
    for j in jobs:
        uniq.setdefault(j["u"], j)
    jobs = list(uniq.values())
    live = {j["u"] for j in jobs}
    keep_after = (date.today() - timedelta(days=45)).isoformat()
    seen = {u: d for u, d in seen.items() if u in live or d >= keep_after}
    _save(STATE / "first_seen.json", seen, pretty=True)
    if REJECTED:
        cache = _load(STATE / "ats_map.json", {})
        for cid in REJECTED:
            cache[cid] = {"ats": "", "slug": "", "checked": TODAY, "rejected": REJECTED[cid]}
        _save(STATE / "ats_map.json", cache, pretty=True)

    boards = sum(1 for c in companies.values() if c.get("board"))
    meta = {"synced_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "jobs": len(jobs),
            "companies_hiring": len({j["c"] for j in jobs}), "boards": boards, "funding_rounds": len(news),
            "hn_thread": thread, "feeds": len(cfg["funding_feeds"]),
            "by_source": {s: sum(1 for j in jobs if j["src"] == s) for s in sorted({j["src"] for j in jobs})}}
    write_outputs(companies, jobs, news, meta)
    log(f"Done: {meta['jobs']} roles at {meta['companies_hiring']} companies ({boards} boards); {meta['by_source']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
