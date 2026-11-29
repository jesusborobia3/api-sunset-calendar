from pathlib import Path

import pytest

from asc import sources

FIX = Path(__file__).parent / "fixtures"


def load(name):
    return (FIX / name).read_text()


def by_version(entries):
    return {e["version"]: e for e in entries}


def test_google_ads_majors_only_with_month_precision():
    got = by_version(sources.google_ads(load("google_ads.txt")))
    assert set(got) == {"v23", "v24", "v25", "v26"}
    assert got["v23"]["released"] == "2026-01-28"
    assert got["v23"]["sunset"] == "2027-02-01"
    assert got["v23"]["precision"] == "month"
    assert got["v26"]["released"] == "2026-10-14"  # "(Latest)" label handled
    assert got["v26"]["sunset"] == "2027-11-01"


def test_google_ads_day_precision_when_page_gives_a_day():
    text = "Released versions v22 October 15, 2025 October 7, 2026 v22 breaking Upcoming versions"
    (e,) = sources.google_ads(text)
    assert e["sunset"] == "2026-10-07" and e["precision"] == "day"


def test_shopify():
    got = by_version(sources.shopify(load("shopify.txt")))
    assert got["2025-04"]["sunset"] == "2026-04-16"
    assert got["2026-01"]["sunset"] == "2027-01-16"
    assert got["2027-01"]["released"] == "2027-01-01"
    assert len(got) == 8


def test_linkedin():
    got = by_version(sources.linkedin(load("linkedin.txt")))
    assert got["202611"]["sunset"] == "2027-11-16"
    assert got["202601"]["sunset"] == "2027-01-15"
    assert got["202601"]["released"] == "2026-01-01"
    assert "unversioned" not in got
    assert len(got) >= 30


def test_github_unscheduled_has_no_date():
    got = by_version(sources.github(load("github.txt")))
    assert got["2022-11-28"]["sunset"] == "2028-03-10"
    assert got["2026-03-10"]["sunset"] is None
    assert got["2026-03-10"]["precision"] == "unscheduled"


@pytest.mark.parametrize("name", list(sources.SOURCES))
def test_parsers_fail_loudly_on_changed_page(name):
    with pytest.raises(ValueError):
        sources.SOURCES[name][1]("Totally redesigned page with nothing useful")


def test_ad_manager_csv_exact_dates():
    got = by_version(sources.ad_manager(load("ad_manager.txt")))
    assert set(got) == {"v202511", "v202602", "v202605", "v202608"}
    assert got["v202511"]["sunset"] == "2026-11-30"
    assert got["v202602"]["released"] == "2026-02-19"
    assert "2026-11-30" in got["v202602"]["note"]  # deprecation date kept in the note


def test_klaviyo_sunset_is_release_plus_two_years():
    got = by_version(sources.klaviyo(load("klaviyo.txt")))
    assert got["2025-01-15"]["sunset"] == "2027-01-15"
    assert got["2026-10-15"]["sunset"] == "2028-10-15"
    assert all(e["precision"] == "rule" for e in got.values())
    assert not any(v.endswith(".pre") for v in got)
    assert "2023-06-15" not in got  # only the picker, not the examples in the text


def test_klaviyo_leap_day():
    assert sources._add_years(sources.date(2028, 2, 29), 2) == sources.date(2030, 2, 28)


def test_klaviyo_fails_if_policy_changes():
    text = load("klaviyo.txt").replace(sources.KLAVIYO_RULE, "Retired 18 months after release")
    with pytest.raises(ValueError):
        sources.klaviyo(text)


def test_dv360_latest_has_no_sunset():
    got = by_version(sources.dv360(load("dv360.txt")))
    assert got["v4"]["sunset"] is None and got["v4"]["precision"] == "unscheduled"
    assert got["v3"]["released"] == "2023-10-31"
    assert got["v3"]["sunset"] == "2025-10-07"
    assert got["v1"]["sunset"] == "2023-09-14"


def test_cm360_not_yet_announced():
    (e,) = sources.cm360(load("cm360.txt"))
    assert e["version"] == "v5" and e["sunset"] is None


def test_cm360_announced_row():
    text = ("API Version Deprecation Date Sunset Date v5 Not yet announced Not yet announced "
            "v4 March 3, 2026 October 6, 2026")
    got = by_version(sources.cm360(text))
    assert got["v4"]["sunset"] == "2026-10-06"
    assert got["v4"]["note"] == "Deprecated 2026-03-03"
