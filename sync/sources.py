"""Where companies come from: YC's public directory, funding-news RSS, and HN's monthly hiring thread."""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from typing import Any

from .enrich import strip_html
from .http import fetch_text, try_json

# ---------- YC ----------


def yc_companies(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    data = try_json(cfg["url"], timeout=60) or []
    out = []
    for c in data:
        m = re.search(r"(\d{4})", str(c.get("batch") or ""))
        year = int(m.group(1)) if m else 0
        size = int(c.get("team_size") or 0)
        if year < cfg.get("min_year", 2022) or (size and size > cfg.get("max_team", 150)):
            continue
        if str(c.get("status") or "Active") != "Active":
            continue
        out.append({
            "name": c.get("name") or c.get("slug"), "yc_slug": c.get("slug") or "",
            "website": c.get("website") or "", "one_liner": (c.get("one_liner") or "")[:160],
            "batch": c.get("batch") or "", "year": year, "team_size": size or None,
            "industry": c.get("industry") or "", "regions": c.get("regions") or [],
            "location": c.get("all_locations") or "", "logo": c.get("small_logo_thumb_url") or "",
            "yc_url": c.get("url") or f"https://www.ycombinator.com/companies/{c.get('slug')}",
            "ecosystem": "YC",
        })
    return out


# ---------- funding news ----------

_VERB = r"(?:raises|raised|secures|secured|bags|lands|closes|nabs|gets|snags|picks up|scores|collects|banks)"
_HEADLINE_RE = re.compile(rf"^(?P<who>.{{2,90}}?)\s+{_VERB}\b(?P<rest>.*)$", re.I)
_AMOUNT_RE = re.compile(r"((?:US)?\$|€|£|₹|Rs\.?|INR)\s?([\d.,]+)\s?(million|mn|m|billion|bn|b|crore|cr|lakh|k)?\b", re.I)
_ROUND_RE = re.compile(r"\b(pre-seed|seed|pre-series [a-e]|series [a-h]|growth|bridge|angel)\b", re.I)
_DESCRIPTOR = re.compile(
    r"^(?:.*?\b(?:startup|start-up|platform|company|firm|maker|provider|developer|unicorn|backed|based|"
    r"founded|led|owned|alum[ns]?|giant|player|brand|app|marketplace|fintech|healthtech|edtech|"
    r"agritech|insurtech|proptech|deeptech|spinout|spin-off)\b[\s,:]+)", re.I)


def headline_company(title: str) -> str:
    """'YC-backed Signatur Biosciences raises $5M ...' -> 'Signatur Biosciences'. '' if unsure."""
    m = _HEADLINE_RE.match(html.unescape(title or "").strip())
    if not m:
        return ""
    who = m.group("who").strip(" :,-")
    who = re.sub(r"^(?:exclusive|breaking|funding|report)\s*[:|-]\s*", "", who, flags=re.I)
    who = who.split(",")[0].strip()  # "Vuon, founded by Stripe alums" -> "Vuon"
    while True:
        stripped = _DESCRIPTOR.sub("", who, count=1).strip()
        if stripped == who or not stripped:
            break
        who = stripped
    who = re.sub(r"^[A-Z][A-Za-z]+(?:'s|’s)\s+", "", who)  # "Hungary's Nesprit" -> "Nesprit"
    words = who.split()
    if not 1 <= len(words) <= 4 or not who[:1].isupper():
        return ""
    if who.lower() in {"it", "this startup", "the startup", "we", "they"}:
        return ""
    return who


def headline_amount_round(title: str) -> tuple[str, str]:
    t = html.unescape(title or "")
    a = _AMOUNT_RE.search(t)
    r = _ROUND_RE.search(t)
    amt = ""
    if a:
        unit = (a.group(3) or "").lower()
        unit = {"million": "M", "mn": "M", "m": "M", "billion": "B", "bn": "B", "b": "B",
                "crore": " Cr", "cr": " Cr", "lakh": " L", "k": "K"}.get(unit, "")
        sym = a.group(1).upper().replace("US$", "$").replace("RS.", "₹").replace("RS", "₹").replace("INR", "₹")
        amt = f"{sym}{a.group(2).rstrip('.,')}{unit}"
    return amt, (r.group(1).title() if r else "")


def _pubdate(raw: str) -> str:
    try:
        return parsedate_to_datetime(raw).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return (raw or "")[:10]


def funding_news(feeds: list[dict[str, str]]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for feed in feeds:
        try:
            root = ET.fromstring(fetch_text(feed["url"], timeout=20).encode("utf-8"))
        except Exception:  # noqa: BLE001 - a dead feed shouldn't stop the sync
            continue
        for item in root.iter("item"):
            title = html.unescape((item.findtext("title") or "").strip())
            company = headline_company(title)
            amount, rnd = headline_amount_round(title)
            if not company or not (amount or rnd):
                continue
            key = company.lower()
            if key in seen:
                continue
            seen.add(key)
            out.append({"company": company, "amount": amount, "round": rnd, "headline": title[:180],
                        "url": (item.findtext("link") or "").strip(), "date": _pubdate(item.findtext("pubDate") or ""),
                        "source": feed["name"], "region": feed.get("region", "")})
    out.sort(key=lambda x: x["date"], reverse=True)
    return out


# ---------- Hacker News "Who is hiring?" ----------

_ROLE_HINT = re.compile(r"engineer|developer|manager|designer|scientist|analyst|lead|founding|head|"
                        r"marketing|sales|ops|operations|product|recruit|intern|researcher|staff", re.I)


def hn_hiring(cfg: dict[str, str]) -> tuple[str, list[dict[str, str]]]:
    """Top-level posts from the latest thread. Links back to the comment; emails are never copied."""
    search = try_json(cfg["search"]) or {}
    hits = [h for h in search.get("hits", []) if "who is hiring" in (h.get("title") or "").lower()]
    if not hits:
        return "", []
    story = hits[0]
    item = try_json(cfg["item"].format(id=story["objectID"]), timeout=60) or {}
    out = []
    for ch in item.get("children") or []:
        text = strip_html((ch.get("text") or "").replace("<p>", "\n"))
        if not text or len(text) < 40:
            continue
        head = text.split("\n")[0][:300]
        parts = [p.strip() for p in re.split(r"\s+\|\s+", head) if p.strip()]
        if len(parts) < 2:
            continue
        company = re.sub(r"\(.*?\)|https?://\S+", "", parts[0]).strip()[:60]
        if not company or ":" in company or len(company) > 40 or re.search(r"\bstartup\b|^remote$|^hiring", company, re.I):
            continue
        role = next((p for p in parts[1:] if _ROLE_HINT.search(p)), "Multiple roles")
        location = next((p for p in parts[1:] if p is not role and len(p) <= 60 and
                         re.search(r"remote|onsite|on-site|hybrid|[A-Z][a-z]+, ?[A-Z]", p)), "")
        body = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[email]", text)
        out.append({"company": company, "title": role[:120], "location": location[:120],
                    "text": body[:3000], "url": f"https://news.ycombinator.com/item?id={ch.get('id')}",
                    "posted": str(ch.get("created_at") or "")[:10]})
    return story.get("title") or "", out
