# api-sunset-calendar

When does each version of the APIs your integrations depend on stop working? This repo reads the official
version pages every week and publishes the sunset dates as:

- `calendar.ics`: subscribe from Google Calendar, Outlook or Apple Calendar and the dates show up on their own.
- `data/versions.json`: one record per version, with release date, sunset date, precision and source URL.
- `data/status.json`: which sources were read correctly on the last run.

## Sources (piece 1)

| Platform | API | Official page | Notes |
|---|---|---|---|
| Google | Google Ads API | [sunset-dates](https://developers.google.com/google-ads/api/docs/sunset-dates) | Major versions only. Many dates are month-only ("tentative"): they show as tentative events on the 1st of the month. |
| Shopify | Admin & Storefront API | [versioning](https://shopify.dev/docs/api/usage/versioning) | After the date Shopify doesn't fail: it silently answers with the oldest supported version. |
| LinkedIn | Marketing API | [migrations](https://learn.microsoft.com/en-us/linkedin/marketing/integrations/migrations) | `Linkedin-Version: YYYYMM`, monthly releases. |
| GitHub | REST API | [api-versions](https://docs.github.com/en/rest/about-the-rest-api/api-versions) | `X-GitHub-Api-Version`. |

The official page always wins. Each record links to it, along with the date it was last read.

## How it works

```
python -m asc.build .     # fetch, parse, write data/ and calendar.ics
python -m pytest -q       # parsers are tested on saved page fixtures
```

- If a source fails (network, or a page redesign that the parser no longer understands), last week's records for that source are kept and `status.json` says so.
- Versions that drop off an official page after they retire are kept as history, with `removed_from_source`.

## Roadmap

Static web page with the upcoming sunsets, more sources (Meta Graph/Marketing API, Klaviyo, Pinterest, Microsoft Advertising), a weekly GitHub Actions run, and a GitHub Action that finds pinned versions in your code and warns before they retire.

## License

Code: MIT. Data: the dates are facts taken from the vendors' public docs; the compilation is CC0.
