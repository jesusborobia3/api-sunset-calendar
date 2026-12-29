import csv
import json
import xml.dom.minidom
from datetime import date

from asc import build, site
from test_build import fake_fetch

TODAY = date(2026, 11, 29)


def _repo(tmp_path, today=TODAY, previous=()):
    entries, status = build.collect(list(previous), fetcher=fake_fetch(), today=today)
    (tmp_path / "data").mkdir(exist_ok=True)
    (tmp_path / "data" / "versions.json").write_text(json.dumps(entries))
    (tmp_path / "data" / "status.json").write_text(json.dumps({"generated": "2026-11-29T00:00:00+00:00",
                                                               "sources": status}))
    return entries


def test_site_has_one_ics_per_api_and_all_files(tmp_path):
    entries = _repo(tmp_path)
    out = site.build(tmp_path, today=TODAY)
    names = {e["api"] for e in entries}
    assert {p.stem for p in (out / "ics").glob("*.ics")} == {site.slug(a) for a in names}
    for f in ("index.html", "feed.xml", "calendar.ics", "data/versions.json", "data/status.json", ".nojekyll"):
        assert (out / f).exists(), f
    shop = (out / "ics" / "shopify-admin-storefront-api.ics").read_text()
    assert "Shopify" in shop and "LinkedIn" not in shop
    assert "X-WR-CALNAME:Shopify Admin & Storefront API sunsets" in shop


def test_versions_csv_includes_all_fields_and_links_from_footer(tmp_path):
    entries = _repo(tmp_path)
    entries[-1].update(previous_sunset="2026-10-01", removed_from_source="2026-11-29",
                       note='Café, "tentative"\nCheck again')
    (tmp_path / "data" / "versions.json").write_text(json.dumps(entries))
    out = site.build(tmp_path, today=TODAY)
    with (out / "versions.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    fields = set().union(*entries)
    assert rows == [{k: "" if e.get(k) is None else str(e[k]) for k in fields} for e in entries]
    footer = (out / "index.html").read_text().rsplit("</ul>", 1)[-1]
    assert 'href="versions.csv"' in footer


def test_versions_csv_is_empty_without_entries(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "versions.json").write_text("[]")
    out = site.build(tmp_path, today=TODAY)
    assert (out / "versions.csv").read_bytes() == b""


def test_index_splits_upcoming_past_and_unscheduled(tmp_path):
    entries = _repo(tmp_path)
    up, uns, past = site.split(entries, TODAY)
    assert len(up) + len(uns) + len(past) == len(entries)
    assert all(e["sunset"] >= "2026-11-29" for e in up) and all(not e["sunset"] for e in uns)
    html = site.render_index(entries, {"sources": {}}, TODAY)
    assert html.count('<tr data-api="') == len(entries)
    up_html = html.split('id="upcoming"')[1].split("</table>")[0]
    assert up_html.count("<tr data-api") == len(up)
    assert "month only" in html  # Google Ads month-only dates are labelled


def test_index_warns_about_failed_source():
    html = site.render_index([], {"sources": {"shopify": {"ok": False}}}, TODAY)
    assert "could not read: shopify" in html


def test_index_escapes_vendor_text():
    e = {"platform": "X", "api": "<b>API</b>", "version": "1\"", "sunset": "2027-01-01", "precision": "day",
         "source": "https://example.org/?a=1&b=2", "note": "<script>", "checked": "2026-11-29"}
    html = site.render_index([e], {"sources": {}}, TODAY)
    assert "<script>alert" not in html and "&lt;script&gt;" in html and "a=1&amp;b=2" in html


def test_rss_valid_and_only_news(tmp_path):
    entries = _repo(tmp_path)
    rss = site.render_rss(entries)
    xml.dom.minidom.parseString(rss)
    # Sunsets already past when first read are not news.
    assert "Display &amp; Video 360 API v1:" not in rss
    n = sum(1 for e in entries if e["sunset"] and e["sunset"] >= "2026-11-29")
    assert rss.count("<item>") == n


def test_sunset_seen_kept_and_changes_flagged():
    first, _ = build.collect([], fetcher=fake_fetch(), today=date(2026, 11, 22))
    for e in first:
        if e["source_id"] == "shopify" and e["version"] == "2026-01":
            e["sunset"] = "2026-12-01"  # pretend Shopify moved the date since last week
    second, _ = build.collect(first, fetcher=fake_fetch(), today=TODAY)
    (moved,) = [e for e in second if e["source_id"] == "shopify" and e["version"] == "2026-01"]
    assert moved["sunset_seen"] == "2026-11-29" and moved["previous_sunset"] == "2026-12-01"
    same = [e for e in second if e["source_id"] == "linkedin"][0]
    assert same["sunset_seen"] == "2026-11-22" and "previous_sunset" not in same
    assert "(was 2026-12-01)" in site.render_rss(second)
