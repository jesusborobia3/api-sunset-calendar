# Launch checklist

Target: public repo `api-sunset-calendar` on the project's GitHub account, site on GitHub Pages
(`https://<account>.github.io/api-sunset-calendar/`).

## Before the first push

- [x] `python3 -m pytest -q` green (45 tests).
- [x] `data/versions.json` built from the official pages on 2026-11-29; all 8 sources `ok` in `data/status.json`.
- [x] robots.txt of every source allows the pages that are read.

## Publish

1. Create the public repo with the API (`POST /user/repos`), push `main`.
2. Pages: source **GitHub Actions** (`POST /repos/{owner}/{repo}/pages` with `build_type: workflow`).
3. The push runs `pages.yml` (tests, site build, deploy) and `action-test.yml` (the action on the sample repos).
   `weekly.yml` runs on Mondays at 06:23 UTC.
4. `curl -sI` on the Pages URL, `calendar.ics`, `feed.xml` and one `ics/<api>.ics` returns 200.
5. Open the issues in `ISSUES.md` with the label `good first issue`.

## Repo settings

- Description: "Sunset dates of API versions (Shopify, Google Ads, LinkedIn, GitHub, Klaviyo, Ad Manager, DV360, CM360) as ICS, JSON and RSS, read weekly from the official pages. Plus a GitHub Action that flags pinned versions."
- Topics: `api`, `deprecation`, `sunset`, `ical`, `shopify`, `google-ads`, `github-actions`, `open-data`.
- Website: the Pages URL.

## Marketplace

Listing the action in the GitHub Marketplace needs the owner to accept the Marketplace terms in
the web UI. Not done by the agent. `uses: <account>/api-sunset-calendar@main` works without it.

## Facts for posts (data read 2026-11-29)

- 77 versions from 8 official pages. Next sunsets: Ad Manager v202511 on 2026-11-30, Klaviyo 2025-01-15 and
  LinkedIn 202601 on 2027-01-15, Shopify 2026-01 on 2027-01-16, Google Ads v23 in February 2027.
- Every platform publishes it differently: Google Ads gives months only (shown as tentative events on the 1st),
  Ad Manager has exact days only in a CSV, Klaviyo has no table and retires each revision 2 years after release,
  LinkedIn ships one version a month and keeps each for about a year.
- Shopify doesn't error when a version retires: it answers with the oldest supported one, so integrations change
  behaviour without failing.
- The action reads code for pinned versions (URLs, headers, `api_version` settings) of the 8 APIs, writes an
  annotation on the line and fails only if a version is already retired (configurable). It makes no network calls
  by default.
- Not covered: Meta, Pinterest, Microsoft Advertising (good first issues).
