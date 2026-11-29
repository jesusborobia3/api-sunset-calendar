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
        "precision": precision,  # "day", "month", "rule" (computed from a published policy) or "unscheduled"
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


AD_MANAGER_URL = "https://developers.google.com/static/ad-manager/downloads/api-schedule.csv"
AD_MANAGER_PAGE = "https://developers.google.com/ad-manager/api/deprecation"


def ad_manager(text):
    """Google's own CSV with exact dates (the page only gives months)."""
    if "version,releaseDate,deprecationDate,sunsetDate" not in text:
        raise ValueError("ad_manager: CSV header changed")
    pat = re.compile(r"\b(v20\d{4}),(\d{4}-\d\d-\d\d),(\d{4}-\d\d-\d\d),(\d{4}-\d\d-\d\d)")
    out = [_entry("Google", "Google Ad Manager API", v, date.fromisoformat(sun), "day",
                  AD_MANAGER_PAGE, released=date.fromisoformat(rel),
                  note=f"Deprecated from {dep}. Dates from Google's api-schedule.csv")
           for v, rel, dep, sun in pat.findall(text)]
    if not out:
        raise ValueError("ad_manager: no versions parsed")
    return out


KLAVIYO_URL = "https://developers.klaviyo.com/en/docs/api_versioning_and_deprecation_policy"
KLAVIYO_RULE = "Retired 2 years after release"


def _add_years(d, n):
    try:
        return d.replace(year=d.year + n)
    except ValueError:  # 29 February
        return d.replace(year=d.year + n, day=28)


def klaviyo(text):
    """Klaviyo publishes a rule, not a table: sunset = release + 2 years.

    The revisions come from the docs version picker, which lists the
    revisions that are still live."""
    if KLAVIYO_RULE not in text:
        raise ValueError("klaviyo: policy text changed")
    start = text.find("Search the docs")
    end = text.find("Changelog", start)
    if start < 0 or end < 0:
        raise ValueError("klaviyo: version picker not found")
    out = {}
    for v in re.findall(r"\bv(20\d\d-\d\d-\d\d)\b(?!\.pre)", text[start:end]):
        rel = date.fromisoformat(v)
        out[v] = _entry("Klaviyo", "Klaviyo API", v, _add_years(rel, 2), "rule", KLAVIYO_URL,
                        released=rel,
                        note="Computed from Klaviyo's policy (retired 2 years after release). "
                             "Header revision: " + v)
    if not out:
        raise ValueError("klaviyo: no revisions parsed")
    return list(out.values())


DV360_URL = "https://developers.google.com/display-video/api/deprecations"


def dv360(text):
    start = text.find("API Version Release Date Deprecation Date Sunset Date")
    if start < 0:
        raise ValueError("dv360: table not found")
    end = text.find("Feature Deprecations", start)
    chunk = text[start:end if end > 0 else start + 2000]
    rows = re.split(r"\s(?=v\d+ )", " " + chunk)
    out = []
    for row in rows:
        m = re.match(rf"\s*(v\d+) ({DAY_DATE})((?: {DAY_DATE}){{0,2}})", row)
        if not m:
            continue
        v, rel, rest = m.groups()
        later = re.findall(DAY_DATE, rest)
        sun = parse_day(later[1]) if len(later) == 2 else None
        out.append(_entry("Google", "Display & Video 360 API", v, sun,
                          "day" if sun else "unscheduled", DV360_URL, released=parse_day(rel),
                          note=f"Deprecated {parse_day(later[0]).isoformat()}" if later else ""))
    if not out:
        raise ValueError("dv360: no versions parsed")
    return out


CM360_URL = "https://developers.google.com/doubleclick-advertisers/deprecation"


def cm360(text):
    start = text.find("API Version Deprecation Date Sunset Date")
    if start < 0:
        raise ValueError("cm360: table not found")
    chunk = text[start:start + 1500]
    cell = rf"(?:{DAY_DATE}|Not yet announced)"
    out = []
    for v, dep, sun in re.findall(rf"\b(v\d+(?:\.\d+)?) ({cell}) ({cell})", chunk):
        sd = parse_day(sun) if sun != "Not yet announced" else None
        out.append(_entry("Google", "Campaign Manager 360 API", v, sd,
                          "day" if sd else "unscheduled", CM360_URL,
                          note="" if dep == "Not yet announced" else "Deprecated " + parse_day(dep).isoformat()))
    if not out:
        raise ValueError("cm360: no versions parsed")
    return out


SOURCES = {
    "google_ads": (GOOGLE_ADS_URL, google_ads),
    "shopify": (SHOPIFY_URL, shopify),
    "linkedin": (LINKEDIN_URL, linkedin),
    "github": (GITHUB_URL, github),
    "ad_manager": (AD_MANAGER_URL, ad_manager),
    "klaviyo": (KLAVIYO_URL, klaviyo),
    "dv360": (DV360_URL, dv360),
    "cm360": (CM360_URL, cm360),
}
