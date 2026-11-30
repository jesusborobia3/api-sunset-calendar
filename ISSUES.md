# Good first issues (to open at launch)

## 1. Add Pinterest API versions

Pinterest's versioning page is rendered with JavaScript, so `curl` gets an empty shell. Find a
static source (a JSON the page loads, an OpenAPI spec in Pinterest's GitHub, or a changelog) and
add a parser in `asc/sources.py` with a saved fixture in `tests/fixtures/`. If there is no static
source, say so in the issue and we close it.

## 2. Add Meta Graph / Marketing API versions

The changelog page returns an empty page to `curl`. Proposal: a hand-kept
`data/manual/meta.csv` (version, released, sunset, source URL) that `asc.build` merges with
`precision: "day"` and `checked` set to the date the row was edited. Include the current
versions with their dates from developers.facebook.com.

## 3. Add Microsoft Advertising (Bing Ads) API

There is no sunset table, but the release notes announce when an old version stops working.
Find the page that states it for v13 and decide whether it fits as `precision: "unscheduled"`
plus a note, or as a dated record.

## 4. Recognise versions set through SDK config

`asc/check.py` finds URLs, headers and `api_version = "..."` near the platform name. It misses
some SDK forms, for example:

- `ShopifyAPI::Context.setup(api_version: "2025-07", ...)` (Ruby)
- `shopifyApi({ apiVersion: ApiVersion.July25 })` (Node, enum names)
- `GoogleAdsClient.load_from_storage(version="v19")` (Python)

Add a pattern and a line in `tests/sample_repos/` for each one you add.

## 5. One CSV export

`data/versions.json` is fine for code; a spreadsheet user wants a CSV. Write
`site/versions.csv` from `asc.site` with the same fields and link it from the page footer.

## 6. Add an API you depend on

Pick an API with versioned releases and a public sunset date (TikTok Business, Amazon SP-API,
Stripe, Twilio, HubSpot…). Check its `robots.txt` allows the page, add the parser, a fixture and
a row in the README sources table.
