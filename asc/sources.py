"""Parsers for the official version/sunset pages of each API.

Each parser takes the page *text* (HTML already flattened with
`asc.text.flatten`) and returns a list of dicts with the keys of
`asc.model.Entry`. Parsers never fetch: `asc.fetch` does that, so the
tests can run on saved fixtures.
"""
import re
from datetime import date, datetime

MONTHS = {m: i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"], start=1)}
MONTH_RE = "(?:" + "|".join(MONTHS) + ")"
DAY_DATE = rf"{MONTH_RE} \d{{1,2}}, \d{{4}}"
MONTH_DATE = rf"{MONTH_RE} \d{{4}}"


def parse_day(s):
    return datetime.strptime(s.strip(), "%B %d, %Y").date()


def parse_month(s):
    m, y = s.strip().split()
    return date(int(y), MONTHS[m], 1)


def _entry(platform, api, version, sunset, precision, source, released=None, note=""):
    return {
        "platform": platform,
        "api": api,
        "version": version,
        "released": released.isoformat() if released else None,
        "sunset": sunset.isoformat() if sunset else None,
        "precision": precision,  # "day", "month" or "unscheduled"
        "source": source,
        "note": note,
    }


GOOGLE_ADS_URL = "https://developers.google.com/google-ads/api/docs/sunset-dates"


def google_ads(text):
    """Major versions only: minor versions share the major's sunset."""
    start = text.find("Released versions")
    if start < 0:
        raise ValueError("google_ads: table not found")
    end = text.find("Upcoming versions", start)
    chunk = text[start:end if end > 0 else None]
    out = {}
    pat = re.compile(rf"\b(v\d{{2,3}})(?: \(Latest\))? ({DAY_DATE}) ({DAY_DATE}|{MONTH_DATE})")
    for v, rel, sun in pat.findall(chunk):
        if v in out:
            continue
        if re.fullmatch(DAY_DATE, sun):
            sd, prec = parse_day(sun), "day"
        else:
            sd, prec = parse_month(sun), "month"
        out[v] = _entry("Google", "Google Ads API", v, sd, prec, GOOGLE_ADS_URL,
                        released=parse_day(rel),
                        note="" if prec == "day" else "Tentative: any day of that month")
    if not out:
        raise ValueError("google_ads: no versions parsed")
    return list(out.values())


SHOPIFY_URL = "https://shopify.dev/docs/api/usage/versioning"


def shopify(text):
    start = text.find("Stable version Release date Accessible until")
    if start < 0:
        raise ValueError("shopify: table not found")
    chunk = text[start:start + 4000]
    pat = re.compile(rf"\b(20\d\d-\d\d) ({DAY_DATE}) ({DAY_DATE})")
    out = [
        _entry("Shopify", "Shopify Admin & Storefront API", v, parse_day(sun), "day",
               SHOPIFY_URL, released=parse_day(rel),
               note="After this date Shopify silently falls forward to the oldest supported version")
        for v, rel, sun in pat.findall(chunk)
    ]
    if not out:
        raise ValueError("shopify: no versions parsed")
    return out


LINKEDIN_URL = "https://learn.microsoft.com/en-us/linkedin/marketing/integrations/migrations"


def linkedin(text):
    pat = re.compile(
        rf"version (20\d{{4}}) \(({MONTH_DATE})\) to migrate to the latest versions\. ({DAY_DATE})")
    out = []
    seen = set()
    for v, rel, sun in pat.findall(text):
        if v in seen:
            continue
        seen.add(v)
        out.append(_entry("LinkedIn", "LinkedIn Marketing API", v, parse_day(sun), "day",
                          LINKEDIN_URL, released=parse_month(rel),
                          note="Header Linkedin-Version: " + v))
    if not out:
        raise ValueError("linkedin: no versions parsed")
    return out


GITHUB_URL = "https://docs.github.com/en/rest/about-the-rest-api/api-versions"


def github(text):
    start = text.find("API version End of support date")
    if start < 0:
        raise ValueError("github: table not found")
    chunk = text[start:start + 1000]
    pat = re.compile(rf"\b(20\d\d-\d\d-\d\d) ({DAY_DATE}|Not yet scheduled)")
    out = []
    for v, sun in pat.findall(chunk):
        if sun == "Not yet scheduled":
            out.append(_entry("GitHub", "GitHub REST API", v, None, "unscheduled", GITHUB_URL,
                              released=date.fromisoformat(v),
                              note="Header X-GitHub-Api-Version: " + v))
        else:
            out.append(_entry("GitHub", "GitHub REST API", v, parse_day(sun), "day", GITHUB_URL,
                              released=date.fromisoformat(v),
                              note="Header X-GitHub-Api-Version: " + v))
    if not out:
        raise ValueError("github: no versions parsed")
    return out


SOURCES = {
    "google_ads": (GOOGLE_ADS_URL, google_ads),
    "shopify": (SHOPIFY_URL, shopify),
    "linkedin": (LINKEDIN_URL, linkedin),
    "github": (GITHUB_URL, github),
}
