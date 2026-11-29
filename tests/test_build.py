from datetime import date
from pathlib import Path

from asc import build, ics, sources

FIX = Path(__file__).parent / "fixtures"
PAGES = {
    sources.GOOGLE_ADS_URL: "google_ads.txt",
    sources.SHOPIFY_URL: "shopify.txt",
    sources.LINKEDIN_URL: "linkedin.txt",
    sources.GITHUB_URL: "github.txt",
    sources.AD_MANAGER_URL: "ad_manager.txt",
    sources.KLAVIYO_URL: "klaviyo.txt",
    sources.DV360_URL: "dv360.txt",
    sources.CM360_URL: "cm360.txt",
}


def fake_fetch(broken=()):
    def f(url):
        if url in broken:
            raise OSError("boom")
        return (FIX / PAGES[url]).read_text()
    return f


def test_collect_all_ok_sorted_by_sunset():
    entries, status = build.collect([], fetcher=fake_fetch(), today=date(2026, 11, 29))
    assert all(s["ok"] for s in status.values())
    dated = [e["sunset"] for e in entries if e["sunset"]]
    assert dated == sorted(dated)
    assert entries[-1]["sunset"] is None  # unscheduled at the end
    assert {e["source_id"] for e in entries} == set(sources.SOURCES)


def test_failed_source_keeps_previous_entries():
    first, _ = build.collect([], fetcher=fake_fetch(), today=date(2026, 11, 22))
    n_shop = sum(e["source_id"] == "shopify" for e in first)
    second, status = build.collect(first, fetcher=fake_fetch({sources.SHOPIFY_URL}),
                                   today=date(2026, 11, 29))
    assert status["shopify"]["ok"] is False and "boom" in status["shopify"]["error"]
    kept = [e for e in second if e["source_id"] == "shopify"]
    assert len(kept) == n_shop and kept[0]["checked"] == "2026-11-22"


def test_ics_is_valid_enough():
    entries, _ = build.collect([], fetcher=fake_fetch(), today=date(2026, 11, 29))
    out = ics.render(entries)
    assert out.startswith("BEGIN:VCALENDAR\r\n") and out.endswith("END:VCALENDAR\r\n")
    n = sum(1 for e in entries if e["sunset"])
    assert out.count("BEGIN:VEVENT") == n
    assert all(len(l.encode()) <= 75 for l in out.split("\r\n"))
    uids = [l for l in out.split("\r\n") if l.startswith("UID:")]
    assert len(uids) == len(set(uids))
    assert "STATUS:TENTATIVE" in out  # Google Ads month-only dates
    assert "DTSTART;VALUE=DATE:20270116" in out  # Shopify 2026-01


def test_ics_escapes_and_folds_utf8():
    e = {"platform": "X", "api": "Ñandú API, v1; beta", "version": "1", "sunset": "2027-01-01",
         "precision": "day", "note": "é" * 80, "source": "https://example.org"}
    out = ics.render([e])
    assert "Ñandú API\\, v1\\; beta" in out.replace("\r\n ", "")
    out.encode("utf-8")  # no broken sequences


def test_versions_that_leave_the_page_are_kept_as_history():
    old = {"platform": "Google", "api": "Google Ads API", "version": "v22", "released": "2025-10-15",
           "sunset": "2026-10-07", "precision": "day", "source": sources.GOOGLE_ADS_URL, "note": "",
           "source_id": "google_ads", "checked": "2026-09-01"}
    entries, _ = build.collect([old], fetcher=fake_fetch(), today=date(2026, 11, 29))
    (v22,) = [e for e in entries if e["version"] == "v22"]
    assert v22["removed_from_source"] == "2026-11-29" and v22["checked"] == "2026-09-01"
    again, _ = build.collect(entries, fetcher=fake_fetch(), today=date(2026, 12, 6))
    (v22,) = [e for e in again if e["version"] == "v22"]
    assert v22["removed_from_source"] == "2026-11-29"


def test_ics_marks_policy_dates_as_expected():
    entries, _ = build.collect([], fetcher=fake_fetch(), today=date(2026, 11, 29))
    out = ics.render(entries).replace("\r\n ", "")
    (ev,) = [b for b in out.split("BEGIN:VEVENT") if "Klaviyo API 2025-01-15" in b]
    assert "computed from the vendor's published policy" in ev
    assert "DTSTART;VALUE=DATE:20270115" in ev
