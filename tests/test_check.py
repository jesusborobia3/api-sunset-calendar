import json
from datetime import date
from pathlib import Path

from asc import check

HERE = Path(__file__).parent
SAMPLES = HERE / "sample_repos"
# Frozen copy: the live data/versions.json changes every Monday.
DATA = HERE / "fixtures" / "versions_2026-11-29.json"
ENTRIES = json.loads(DATA.read_text("utf-8"))
TODAY = date(2026, 11, 29)


def found(path, **kw):
    return {(f["source_id"], f["version"]): f
            for f in check.assess(check.scan(path), ENTRIES, TODAY, **kw)}


def test_scan_finds_every_platform():
    f = found(SAMPLES)
    assert set(f) == {
        ("shopify", "2025-07"), ("shopify", "2026-01"), ("shopify", "2026-04"), ("shopify", "2027-01"),
        ("linkedin", "202601"), ("github", "2022-11-28"),
        ("google_ads", "v19"), ("google_ads", "v23"), ("ad_manager", "v202511"),
        ("dv360", "v3"), ("cm360", "v5"), ("klaviyo", "2025-04-15"),
    }


def test_line_numbers_and_files():
    f = found(SAMPLES)
    assert (f[("shopify", "2025-07")]["file"], f[("shopify", "2025-07")]["line"]) == ("shop-app/src/client.js", 2)
    assert f[("shopify", "2026-04")]["line"] == 8
    assert f[("linkedin", "202601")]["line"] == 5
    assert f[("ad_manager", "v202511")]["file"] == "ads-scripts/report.py"


def test_context_words_avoid_false_positives():
    assert check.scan(SAMPLES / "clean") == []


def test_shopify_sdk_versions(tmp_path):
    (tmp_path / "client.ts").write_text("""
        shopifyApi({ apiVersion: ApiVersion.July25 });
        shopifyApi({ apiVersion: ApiVersion.January26 });
        shopifyApi({ apiVersion: ApiVersion.October26 });
        shopifyApi({ apiVersion: ApiVersion.Unstable });
        shopifyApi({ apiVersion: ApiVersion.July250 });
    """)
    (tmp_path / "other.ts").write_text("otherApi({ apiVersion: ApiVersion.July25 });")
    assert [(f["version"], f["line"]) for f in check.scan(tmp_path)] == [
        ("2025-07", 2), ("2026-01", 3), ("2026-10", 4),
    ]


def test_sdk_string_versions(tmp_path):
    (tmp_path / "app.rb").write_text('ShopifyAPI::Context.setup(api_version: "2025-07")')
    (tmp_path / "ads.py").write_text('GoogleAdsClient.load_from_storage(version="v19")')
    assert set(found(tmp_path)) == {("shopify", "2025-07"), ("google_ads", "v19")}


def test_node_modules_skipped():
    assert ("shopify", "2020-01") not in found(SAMPLES)


def test_exclude():
    names = {x["file"] for x in check.scan(SAMPLES, exclude=["ads-scripts"])}
    assert names and not any(n.startswith("ads-scripts/") for n in names)


def test_levels():
    f = found(SAMPLES)
    assert f[("shopify", "2025-07")]["level"] == "error"          # retired
    assert f[("dv360", "v3")]["level"] == "error"
    assert f[("google_ads", "v19")]["state"] == "retired"         # older than oldest listed
    assert f[("ad_manager", "v202511")]["level"] == "warning"     # 1 day left
    assert f[("ad_manager", "v202511")]["days"] == 1
    assert f[("google_ads", "v23")]["level"] == "warning"         # month-only, 64 days
    assert "month only" in f[("google_ads", "v23")]["why"]
    assert f[("shopify", "2027-01")]["level"] == "ok"
    assert f[("cm360", "v5")]["state"] == "unscheduled"


def test_fail_days_and_never_fail():
    f = found(SAMPLES, fail_days=60)
    assert f[("ad_manager", "v202511")]["level"] == "error"
    assert f[("linkedin", "202601")]["level"] == "error"
    assert f[("google_ads", "v23")]["level"] == "warning"
    f = found(SAMPLES, fail_days=-1)
    assert all(x["level"] != "error" for x in f.values())
    assert f[("shopify", "2025-07")]["level"] == "warning"


def test_unknown_newer_version_is_a_notice():
    tmp = check.assess([{"source_id": "shopify", "version": "2099-01", "file": "a", "line": 1, "match": ""}],
                       ENTRIES, TODAY)
    assert tmp[0]["state"] == "unknown" and tmp[0]["level"] == "notice"


def test_numeric_version_order():
    assert check._key("google_ads", "v9") < check._key("google_ads", "v23")


def test_annotations_and_summary():
    fs = check.assess(check.scan(SAMPLES), ENTRIES, TODAY)
    ann = check.annotations(fs)
    assert any(a.startswith("::error file=shop-app/src/client.js,line=2,") for a in ann)
    assert not any("title=Shopify 2027-01" in a for a in ann)  # ok findings are not annotated
    s = check.summary(fs, TODAY)
    assert s.index("Shopify | `2025-07`") < s.index("Shopify | `2027-01`")
    assert "in 1 days" not in s and "in 1 day |" in s


def test_main_exit_codes_and_outputs(tmp_path, monkeypatch, capsys):
    out, summ = tmp_path / "out", tmp_path / "summary"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summ))
    assert check.main([str(SAMPLES), "--data", str(DATA), "--today", "2026-11-29"]) == 1
    assert "errors=3" in out.read_text() and "found=12" in out.read_text()
    assert "API version sunsets" in summ.read_text()
    assert check.main([str(SAMPLES), "--data", str(DATA), "--today", "2026-11-29", "--fail-days", "-1"]) == 0
    assert check.main([str(SAMPLES / "clean"), "--data", str(DATA), "--today", "2026-11-29"]) == 0
    capsys.readouterr()
    check.main([str(SAMPLES / "shop-app"), "--data", str(DATA), "--today", "2026-11-29", "--json"])
    data = json.loads(capsys.readouterr().out)
    assert {d["version"] for d in data} >= {"2025-07", "202601"}


def test_action_yml_runs_the_script_by_path():
    a = (HERE.parent / "action.yml").read_text()
    assert 'python3 "$GITHUB_ACTION_PATH/asc/check.py"' in a
    for inp in ("warn-days", "fail-days", "exclude", "data-url", "path"):
        assert f"  {inp}:" in a


def test_main_paths_relative_to_working_dir(monkeypatch, capsys):
    monkeypatch.chdir(HERE.parent)
    check.main(["tests/sample_repos/shop-app", "--data", str(DATA), "--today", "2026-11-29"])
    assert "::error file=tests/sample_repos/shop-app/src/client.js,line=2," in capsys.readouterr().out
