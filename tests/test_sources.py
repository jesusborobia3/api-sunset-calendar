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
