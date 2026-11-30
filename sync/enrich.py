"""Turn a raw job (title, location text, description) into the fields people filter on.

Every function here is pure and unit-tested in tests/test_enrich.py.
"""

from __future__ import annotations

import html
import re

# ---------- text helpers ----------

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def strip_html(raw: str) -> str:
    return _WS_RE.sub(" ", html.unescape(_TAG_RE.sub(" ", raw or ""))).strip()


# ---------- role track ----------

# Order matters: the first matching track wins.
TRACKS: list[tuple[str, re.Pattern]] = [
    ("Founder's Office & Strategy", re.compile(
        r"founder'?s office|chief of staff|\bstrategy\b|strategic (?:initiatives|planning|projects)|"
        r"biz ?ops|business operations|special projects|generalist|deployment strategist|"
        r"strategy (?:&|and) operations", re.I)),
    ("AI & ML", re.compile(r"\b(?:ml|ai|llm|machine learning|deep learning|research scientist|"
                           r"applied scientist|nlp|computer vision|genai)\b", re.I)),
    ("Data", re.compile(r"\bdata\b|analytics|\banalyst\b|\bbi\b", re.I)),
    ("Product", re.compile(r"product manag|\bpm\b|product owner|program manag|product lead|\bapm\b", re.I)),
    ("Design", re.compile(r"design|\bux\b|\bui\b|brand designer|illustrat", re.I)),
    ("Engineering", re.compile(r"engineer|developer|\bsde\b|swe|devops|\bsre\b|architect|"
                               r"firmware|full[- ]?stack|backend|frontend|mobile|ios|android|qa\b|test", re.I)),
    ("Sales & GTM", re.compile(r"\bsales\b|account exec|\bae\b|\bsdr\b|\bbdr\b|business develop|"
                               r"\bgtm\b|go[- ]to[- ]market|partnership|revenue|deal desk|solutions consult", re.I)),
    ("Marketing & Growth", re.compile(r"marketing|growth|content|community|social media|seo|brand|"
                                      r"communications|\bpr\b|devrel|developer relations|creative", re.I)),
    ("Customer Success", re.compile(r"customer|support|success|onboarding|implementation|"
                                    r"account manag|client", re.I)),
    ("People & Recruiting", re.compile(r"recruit|talent|people|\bhr\b|human resources", re.I)),
    ("Finance & Legal", re.compile(r"financ|account(?:ant|ing)|legal|counsel|compliance|tax|"
                                   r"controller|payroll|risk|audit", re.I)),
    ("Operations", re.compile(r"operations|\bops\b|logistic|supply chain|procurement|"
                              r"fulfil|warehouse|office manag|executive assistant|admin", re.I)),
]


def classify_track(title: str) -> str:
    t = title or ""
    for name, rx in TRACKS:
        if rx.search(t):
            return name
    return "Other"


# ---------- seniority ----------

_INTERN = re.compile(r"\bintern(ship)?\b|\btrainee\b|apprentice|co-?op\b", re.I)
_ENTRY = re.compile(r"\b(?:junior|jr\.?|entry|graduate|new grad|associate|fresher|early career)\b|"
                    r"\b(?:i|1)\b(?!\s*[-/])|\bl1\b", re.I)
_LEAD = re.compile(r"\b(?:head of|director|vp|vice president|chief|cto|cfo|coo|ceo|principal|"
                   r"staff|lead|engineering manager)\b", re.I)
_SENIOR = re.compile(r"\b(?:senior|sr\.?|iii|ii|l3|l4)\b", re.I)


def classify_level(title: str) -> str:
    t = title or ""
    if _INTERN.search(t):
        return "Intern"
    # "Chief of Staff" is a generalist role, not an exec title.
    t_wo_cos = re.sub(r"chief of staff", "", t, flags=re.I)
    if _LEAD.search(t_wo_cos) and not re.search(r"\bassistant\b|\bassociate\b", t_wo_cos, re.I):
        return "Lead"
    if _SENIOR.search(t_wo_cos):
        return "Senior"
    if _ENTRY.search(t_wo_cos):
        return "Entry"
    return "Mid"


def is_founding(title: str) -> bool:
    return bool(re.search(r"\bfounding\b|first (?:engineer|hire)|employee #?\d\b", title or "", re.I))


# ---------- years of experience ----------

_YEARS_RE = re.compile(
    r"(\d{1,2})(?:\s*(?:\+|plus))?\s*(?:(?:-|–|to)\s*(\d{1,2})\s*\+?)?\s*(?:years?|yrs?)\b", re.I)


def min_years(text: str) -> int | None:
    """Smallest 'N years' figure that sits next to the word experience, or None."""
    best: int | None = None
    for m in _YEARS_RE.finditer(text or ""):
        lo = int(m.group(1))
        window = text[max(0, m.start() - 60): m.end() + 80].lower()
        if "experience" not in window and "exp" not in window:
            continue
        if not 0 <= lo <= 20:
            continue
        if any(w in window for w in ("founded", "years old", "in business", "years ago", "vesting")):
            continue
        best = lo if best is None else min(best, lo)
    return best


# ---------- geography ----------

INDIA_PLACES = ("india", "bengaluru", "bangalore", "mumbai", "delhi", "new delhi", "gurgaon",
                "gurugram", "noida", "hyderabad", "pune", "chennai", "kolkata", "ahmedabad",
                "jaipur", "kochi", "indore", "chandigarh", "coimbatore", "patna", "remote - in")

COUNTRY_WORDS: dict[str, tuple[str, ...]] = {
    "US": ("united states", "usa", "u.s.", "san francisco", "new york", "nyc", "seattle", "boston",
           "austin", "chicago", "los angeles", "denver", "miami", "atlanta", "dallas", "palo alto",
           "mountain view", "menlo park", "sf bay", "bay area", "washington, dc", "remote - us",
           "remote (us)", "us-remote", "us remote", "remote, us"),
    "IN": INDIA_PLACES,
    "GB": ("united kingdom", "london", " uk", "uk ", "manchester", "edinburgh", "england"),
    "CA": ("canada", "toronto", "vancouver", "montreal", "ottawa"),
    "DE": ("germany", "berlin", "munich", "hamburg"),
    "FR": ("france", "paris"),
    "NL": ("netherlands", "amsterdam"),
    "IE": ("ireland", "dublin"),
    "ES": ("spain", "madrid", "barcelona"),
    "SG": ("singapore",),
    "AU": ("australia", "sydney", "melbourne"),
    "AE": ("dubai", "abu dhabi", "united arab emirates", "uae"),
    "BR": ("brazil", "são paulo", "sao paulo"),
    "MX": ("mexico",),
    "JP": ("japan", "tokyo"),
    "IL": ("israel", "tel aviv"),
    "CH": ("switzerland", "zurich", "geneva"),
    "SE": ("sweden", "stockholm"),
    "PL": ("poland", "warsaw"),
    "PT": ("portugal", "lisbon"),
}
_US_STATE = re.compile(r",\s*(?:AL|AZ|CA|CO|CT|DC|FL|GA|IL|MA|MD|MI|MN|NC|NJ|NY|OH|OR|PA|TX|UT|VA|WA|WI)\b")
_GLOBAL = re.compile(r"anywhere|worldwide|global|international|all locations|any location|remote-first", re.I)
_REGION = {
    "APAC": re.compile(r"\bapac\b|asia|asia[- ]pacific", re.I),
    "EMEA": re.compile(r"\bemea\b|europe|\beu\b|cet|gmt", re.I),
    "Americas": re.compile(r"americas|\bamer\b|latam|north america|\bna\b|est\b|pst\b", re.I),
}
COUNTRY_NAMES = {"in": "IN", "india": "IN", "us": "US", "usa": "US", "united states": "US",
                 "gb": "GB", "uk": "GB", "united kingdom": "GB"}


def detect_country(location: str, country_hint: str = "") -> str:
    hint = (country_hint or "").strip().lower()
    if hint:
        if hint in COUNTRY_NAMES:
            return COUNTRY_NAMES[hint]
        if len(hint) == 2:
            return hint.upper()
        for code, words in COUNTRY_WORDS.items():
            if hint in words:
                return code
    loc = f" {(location or '').lower()} "
    for code, words in COUNTRY_WORDS.items():
        if any(w in loc for w in words):
            return code
    if _US_STATE.search(location or ""):
        return "US"
    return ""


def work_mode(location: str, *, is_remote: bool = False, workplace: str = "") -> str:
    wp = (workplace or "").lower()
    loc = (location or "").lower()
    if "hybrid" in wp or "hybrid" in loc:
        return "Hybrid"
    if is_remote or "remote" in wp or "remote" in loc or "work from home" in loc or "wfh" in loc:
        return "Remote"
    return "On-site"


def remote_scope(location: str, mode: str, country: str) -> str:
    """For remote roles: who can actually apply. 'Global', a region, a country code, or 'Unclear'."""
    if mode != "Remote":
        return ""
    loc = location or ""
    if _GLOBAL.search(loc):
        return "Global"
    for region, rx in _REGION.items():
        if rx.search(loc):
            return region
    if country:
        return country
    return "Unclear"


def india_ok(country: str, mode: str, scope: str) -> bool:
    """True when someone based in India can realistically take the role."""
    if country == "IN":
        return True
    return mode == "Remote" and scope in ("Global", "APAC", "IN")


# ---------- compensation ----------

_USD_RE = re.compile(r"\$\s?(\d{2,3})(?:[,.]?(\d{3}))?\s*(k)?\s*(?:-|–|to)\s*\$?\s?(\d{2,3})(?:[,.]?(\d{3}))?\s*(k)?", re.I)
_LPA_RE = re.compile(r"(?:₹|inr|rs\.?)?\s*(\d{1,3}(?:\.\d)?)\s*(?:-|–|to)\s*(\d{1,3}(?:\.\d)?)\s*(?:lpa|lakhs?|l\b)", re.I)
_EUR_RE = re.compile(r"[€£]\s?(\d{2,3})(?:[,.]?(\d{3}))?\s*(k)?\s*(?:-|–|to)\s*[€£]?\s?(\d{2,3})(?:[,.]?(\d{3}))?\s*(k)?", re.I)


def extract_salary(text: str, summary: str = "") -> str:
    """Short human salary string, or '' when nothing reliable is stated."""
    if summary:
        return summary.replace("–", "-").strip()[:40]
    t = text or ""
    m = _USD_RE.search(t)
    if m and (m.group(2) or m.group(3) or m.group(5) or m.group(6)):
        lo, hi = int(m.group(1)), int(m.group(4))
        if 30 <= lo <= hi <= 900:
            return f"${lo}k-${hi}k"
    m = _LPA_RE.search(t)
    if m:
        lo, hi = float(m.group(1)), float(m.group(2))
        if 1 <= lo <= hi <= 300:
            return f"₹{m.group(1)}-{m.group(2)} LPA"
    m = _EUR_RE.search(t)
    if m and (m.group(2) or m.group(3) or m.group(5) or m.group(6)):
        sym = "€" if "€" in m.group(0) else "£"
        lo, hi = int(m.group(1)), int(m.group(4))
        if 20 <= lo <= hi <= 900:
            return f"{sym}{lo}k-{sym}{hi}k"
    return ""
