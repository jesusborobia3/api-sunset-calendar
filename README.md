# api-sunset-calendar

When does each version of the APIs your integrations depend on stop working? This repo reads the official
version pages every week and publishes the sunset dates as:

- `calendar.ics`: subscribe from Google Calendar, Outlook or Apple Calendar and the dates show up on their own.
- `data/versions.json`: one record per version, with release date, sunset date, precision and source URL.
- `data/status.json`: which sources were read correctly on the last run.
- A web page with the upcoming sunsets, a filter by API, one `.ics` per API (`ics/<api>.ics`) and an RSS feed
  (`feed.xml`) that gets an item each time a sunset date first appears or changes.

## Sources

| Platform | API | Official page | Notes |
|---|---|---|---|
| Google | Google Ads API | [sunset-dates](https://developers.google.com/google-ads/api/docs/sunset-dates) | Major versions only. Many dates are month-only ("tentative"): they show as tentative events on the 1st of the month. |
| Shopify | Admin & Storefront API | [versioning](https://shopify.dev/docs/api/usage/versioning) | After the date Shopify doesn't fail: it silently answers with the oldest supported version. |
| LinkedIn | Marketing API | [migrations](https://learn.microsoft.com/en-us/linkedin/marketing/integrations/migrations) | `Linkedin-Version: YYYYMM`, monthly releases. |
| GitHub | REST API | [api-versions](https://docs.github.com/en/rest/about-the-rest-api/api-versions) | `X-GitHub-Api-Version`. |
| Google | Ad Manager API | [deprecation](https://developers.google.com/ad-manager/api/deprecation) | Read from Google's own `api-schedule.csv`, which has exact days (the page only gives months). |
| Klaviyo | Klaviyo API | [versioning policy](https://developers.klaviyo.com/en/docs/api_versioning_and_deprecation_policy) | No table: Klaviyo retires each revision 2 years after release. Dates are computed from that rule (`precision: "rule"`), and the parser fails if the policy text changes. |
| Google | Display & Video 360 API | [deprecations](https://developers.google.com/display-video/api/deprecations) | Includes past sunsets (v1 to v3) as history. |
| Google | Campaign Manager 360 API | [deprecation](https://developers.google.com/doubleclick-advertisers/deprecation) | Only v5 is listed today, with no sunset announced. |

`precision` is `day`, `month` (month-only date, shown as a tentative event on the 1st), `rule` (computed from a published policy) or `unscheduled`.

Not covered yet: Meta Graph/Marketing API (the changelog page doesn't load without a browser), Pinterest (rendered with JavaScript) and Microsoft Advertising (no sunset table). PRs welcome.

The official page always wins. Each record links to it, along with the date it was last read.

## How it works

```
python -m asc.build .     # fetch, parse, write data/ and calendar.ics
python -m asc.site .      # build the static site in site/
python -m pytest -q       # parsers are tested on saved page fixtures
```

GitHub Actions runs this every Monday (`weekly.yml`) and redeploys the site on every push (`pages.yml`).

- If a source fails (network, or a page redesign that the parser no longer understands), last week's records for that source are kept and `status.json` says so.
- Versions that drop off an official page after they retire are kept as history, with `removed_from_source`.

## GitHub Action: sunset-check

Scans your repo for pinned API versions and warns before they retire. It uses the dates bundled in this repo
(updated every Monday), so it makes no network calls unless you pass `data-url`.

```yaml
# .github/workflows/api-sunsets.yml
on:
  schedule:
    - cron: "0 7 * * 1"
  pull_request:
jobs:
  sunsets:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: jesusborobia3/api-sunset-calendar@main
        with:
          warn-days: 90   # warning annotation when a version retires within 90 days
          fail-days: 30   # fail the job when it's retired or within 30 days (-1: never fail)
```

Each finding becomes an annotation on the line where the version is pinned, and the job summary gets a table.
Outputs: `found`, `errors`, `warnings`.

What it recognises:

| API | Patterns |
|---|---|
| Shopify | `/admin/api/2025-07/`, `/api/2025-07/graphql.json`, `SHOPIFY_API_VERSION = "2025-07"`. In files that mention Shopify: `api_version = "2025-07"` or `apiVersion: ApiVersion.July25`. |
| LinkedIn | `LinkedIn-Version: 202601` header |
| GitHub REST | `X-GitHub-Api-Version: 2022-11-28` header |
| Google Ads | `googleads.googleapis.com/v23`, `google.ads.googleads.v23`, `version="v23"` in files that mention googleads |
| Google Ad Manager | `/apis/ads/publisher/v202511`, `version="v202511"` in files that mention ad_manager |
| Klaviyo | `revision: "2025-04-15"` in files that mention Klaviyo |
| DV360 / CM360 | `displayvideo.googleapis.com/v4`, `build("displayvideo", "v4")`, same for `dfareporting` |

A version older than the oldest one on the official page counts as retired (Google Ads only lists the live ones).
`node_modules`, `vendor`, `dist` and `build` are skipped. Locally: `python asc/check.py path/to/repo`.

It's regex matching, so it will miss versions built from variables and can, rarely, match something that isn't an
API version. Open an issue with the snippet if it gets one wrong.

## Roadmap

More sources (Meta, Pinterest, TikTok) and more patterns for the Action (SDK config files, Terraform providers).

## License

Code: MIT. Data: the dates are facts taken from the vendors' public docs; the compilation is CC0.
