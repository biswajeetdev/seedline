"""Adapters for public job-board APIs. Each returns (board_name, raw_jobs) or None when the board doesn't exist.

A raw job is a plain dict: title, location, country, remote, workplace, url, posted, dept, text, salary.
Enrichment (track, level, geo, years) happens later in build.py so every source is treated the same.
"""

from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from typing import Any, Callable

from .enrich import strip_html
from .http import fetch_text, try_json

Raw = dict[str, Any]
Board = tuple[str, list[Raw]]

_KEKA_TENANT_RE = re.compile(r"/ats/documents/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/", re.I)


def _date(val: Any) -> str:
    if val in (None, ""):
        return ""
    if isinstance(val, (int, float)):
        secs = val / 1000 if val > 1e11 else val
        return datetime.fromtimestamp(secs, timezone.utc).strftime("%Y-%m-%d")
    return str(val)[:10]


def _raw(**kw: Any) -> Raw:
    base = {"title": "", "location": "", "country": "", "remote": False, "workplace": "",
            "url": "", "posted": "", "dept": "", "text": "", "salary": ""}
    base.update({k: v for k, v in kw.items() if v is not None})
    base["title"] = html.unescape(str(base["title"])).strip()
    return base


def ashby(slug: str) -> Board | None:
    d = try_json(f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true")
    if not isinstance(d, dict) or "jobs" not in d:
        return None
    out = []
    for j in d["jobs"]:
        if j.get("isListed") is False:
            continue
        comp = j.get("compensation") or {}
        addr = ((j.get("address") or {}).get("postalAddress") or {})
        locs = [j.get("location") or ""] + [s.get("location", "") for s in j.get("secondaryLocations") or []]
        out.append(_raw(title=j.get("title"), location=" / ".join(x for x in locs if x),
                        country=addr.get("addressCountry", ""), remote=bool(j.get("isRemote")),
                        workplace=j.get("workplaceType") or "", url=j.get("jobUrl"),
                        posted=_date(j.get("publishedAt")), dept=j.get("department") or j.get("team"),
                        text=(j.get("descriptionPlain") or "")[:6000],
                        salary=comp.get("scrapeableCompensationSalarySummary") or comp.get("compensationTierSummary") or ""))
    return "", out


def greenhouse(slug: str) -> Board | None:
    d = try_json(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true")
    if not isinstance(d, dict) or "jobs" not in d:
        return None
    meta = try_json(f"https://boards-api.greenhouse.io/v1/boards/{slug}") or {}
    out = []
    for j in d["jobs"]:
        out.append(_raw(title=j.get("title"), location=(j.get("location") or {}).get("name", ""),
                        url=j.get("absolute_url"), posted=_date(j.get("first_published") or j.get("updated_at")),
                        dept=", ".join(x.get("name", "") for x in j.get("departments") or [])[:60],
                        text=strip_html(html.unescape(j.get("content") or ""))[:6000]))
    return str(meta.get("name") or ""), out


def lever(slug: str) -> Board | None:
    d = try_json(f"https://api.lever.co/v0/postings/{slug}?mode=json")
    if not isinstance(d, list):
        return None
    out = []
    for j in d:
        cat = j.get("categories") or {}
        lists = " ".join(strip_html(x.get("content", "")) for x in j.get("lists") or [])
        sal = j.get("salaryRange") or {}
        sal_s = ""
        if sal.get("min") and sal.get("max"):
            cur = {"USD": "$", "EUR": "€", "GBP": "£", "INR": "₹"}.get(sal.get("currency", ""), "")
            if cur == "₹":
                sal_s = f"₹{sal['min'] / 1e5:g}-{sal['max'] / 1e5:g} LPA"
            elif cur:
                sal_s = f"{cur}{round(sal['min'] / 1000)}k-{cur}{round(sal['max'] / 1000)}k"
        out.append(_raw(title=j.get("text"), location=" / ".join(cat.get("allLocations") or [cat.get("location") or ""]),
                        country=j.get("country") or "", workplace=j.get("workplaceType") or "",
                        url=j.get("hostedUrl"), posted=_date(j.get("createdAt")),
                        dept=cat.get("team") or cat.get("department"),
                        text=((j.get("descriptionPlain") or "") + " " + lists)[:6000], salary=sal_s))
    return "", out


def workable(slug: str) -> Board | None:
    d = try_json(f"https://apply.workable.com/api/v1/widget/accounts/{slug}")
    if not isinstance(d, dict) or "jobs" not in d:
        return None
    out = []
    for j in d["jobs"]:
        loc = ", ".join(x for x in (j.get("city"), j.get("state"), j.get("country")) if x)
        out.append(_raw(title=j.get("title"), location=loc, country=j.get("country") or "",
                        remote=bool(j.get("telecommuting")), url=j.get("url") or j.get("shortlink"),
                        posted=_date(j.get("published_on") or j.get("created_at")), dept=j.get("department")))
    return str(d.get("name") or ""), out


def recruitee(slug: str) -> Board | None:
    d = try_json(f"https://{slug}.recruitee.com/api/offers/")
    if not isinstance(d, dict) or "offers" not in d:
        return None
    out = []
    name = ""
    for j in d["offers"]:
        name = name or str(j.get("company_name") or "")
        sal = j.get("salary") or {}
        sal_s = f"{sal.get('min')}-{sal.get('max')} {sal.get('currency') or ''}".strip() if sal.get("min") else ""
        out.append(_raw(title=j.get("title"), location=j.get("location") or "", country=j.get("country_code") or "",
                        remote=bool(j.get("remote")), workplace="hybrid" if j.get("hybrid") else "",
                        url=j.get("careers_url"), posted=_date(j.get("published_at")), dept=j.get("department"),
                        text=strip_html((j.get("description") or "") + " " + (j.get("requirements") or ""))[:6000],
                        salary=sal_s[:40]))
    return name, out


def smartrecruiters(slug: str) -> Board | None:
    d = try_json(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=100")
    if not isinstance(d, dict) or not d.get("totalFound"):
        return None
    out = []
    name = ""
    for j in d.get("content") or []:
        name = name or str((j.get("company") or {}).get("name") or "")
        loc = j.get("location") or {}
        wp = "hybrid" if loc.get("hybrid") else ""
        out.append(_raw(title=j.get("name"), location=loc.get("fullLocation") or "", country=loc.get("country") or "",
                        remote=bool(loc.get("remote")), workplace=wp,
                        url=f"https://jobs.smartrecruiters.com/{slug}/{j.get('id')}",
                        posted=_date(j.get("releasedDate")), dept=(j.get("department") or {}).get("label")))
    return name, out


def keka(slug: str) -> Board | None:
    try:
        page = fetch_text(f"https://{slug}.keka.com/careers/")
    except Exception:  # noqa: BLE001 - any failure means "no board"
        return None
    m = _KEKA_TENANT_RE.search(page)
    if not m:
        return None
    d = try_json(f"https://{slug}.keka.com/careers/api/embedjobs/default/active/{m.group(1)}")
    if not isinstance(d, list):
        return None
    out = []
    for j in d:
        locs = j.get("jobLocations") or []
        names = [str(x.get("city") or x.get("name") or "") for x in locs if isinstance(x, dict)]
        remote = any(isinstance(x, dict) and x.get("isRemote") for x in locs)
        out.append(_raw(title=j.get("title"), location=", ".join(n for n in names if n) or "India", country="IN",
                        remote=remote, url=f"https://{slug}.keka.com/careers/jobdetails/{j.get('id')}",
                        posted=_date(j.get("publishedOn") or j.get("createdOn")), dept=j.get("departmentName"),
                        text=strip_html(j.get("description") or "")[:6000]))
    return "", out


ADAPTERS: dict[str, Callable[[str], Board | None]] = {
    "ashby": ashby, "greenhouse": greenhouse, "lever": lever, "workable": workable,
    "recruitee": recruitee, "smartrecruiters": smartrecruiters, "keka": keka,
}
# Probing order for discovery. Keka and SmartRecruiters are only used for configured boards:
# Keka slugs collide with unrelated Indian SMBs, and SmartRecruiters answers 200 for any slug.
PROBE_ORDER = ("ashby", "greenhouse", "lever", "workable", "recruitee")

BOARD_URL = {
    "ashby": "https://jobs.ashbyhq.com/{slug}", "greenhouse": "https://job-boards.greenhouse.io/{slug}",
    "lever": "https://jobs.lever.co/{slug}", "workable": "https://apply.workable.com/{slug}",
    "recruitee": "https://{slug}.recruitee.com", "smartrecruiters": "https://jobs.smartrecruiters.com/{slug}",
    "keka": "https://{slug}.keka.com/careers/",
}


def slug_candidates(name: str, website: str = "", yc_slug: str = "") -> list[str]:
    """Plausible board slugs for a company, most likely first."""
    cands: list[str] = []
    stem = re.sub(r"^https?://(www\.)?", "", website or "").split("/")[0].split(".")[0].lower()
    base = re.sub(r"\(.*?\)", "", name or "").strip().lower()
    for c in (yc_slug, re.sub(r"[^a-z0-9]", "", base), re.sub(r"[^a-z0-9]+", "-", base).strip("-"), stem):
        c = (c or "").strip()
        if len(c) >= 2 and c not in cands:
            cands.append(c)
    return cands[:3]


def probe(name: str, website: str = "", yc_slug: str = "") -> tuple[str, str, Board] | None:
    """First (ats, slug, board) with at least one open role."""
    for slug in slug_candidates(name, website, yc_slug):
        for ats in PROBE_ORDER:
            got = ADAPTERS[ats](slug)
            if got and got[1]:
                return ats, slug, got
    return None
