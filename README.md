# Funda Property Watch with n8n, Slack and Google Sheets

This repository contains an importable **n8n workflow** and a matching **GitHub Action** that run the [Funda Scraper - Netherlands Property Data](https://apify.com/benthepythondev/funda-scraper) Apify Actor on a schedule. Each run cleans the returned Dutch property listings, compares them with the previous snapshot, reports new listings, price drops, price increases, changed fields and removed listings, and sends a digest to Slack with optional Google Sheets rows. It is built for Dutch property investors, makelaars and estate agent lead teams, proptech builders and housing market analysts watching a city or neighbourhood.

The workflow needs one Apify API token and n8n workflow static data. It needs no database, LLM key or separate scraping code. The Actor reads Funda.nl buy or rent listings for the Dutch cities you choose without a Funda login or API key.

## What is in this repository

- `workflows/funda-property-watch.json`: importable n8n workflow with sticky notes, a Set node for every watch setting, listing normalization, snapshot change detection, a Slack digest and Google Sheets append.
- `action.yml` and `scripts/run_funda_watch.py`: composite GitHub Action and standard-library Python CLI that run the same Actor, write a JSON array of changed listing rows plus a plain-text digest, and keep state in an optional JSON file.
- `examples/real-run.json`: five real listing rows from the live Actor run on 17 December 2026 (run `7hgTbKQBjDk8iGIlz`, dataset `Xd40iArtgLHgN7ao0`). The rows include `Kometensingel 122` in Amsterdam at EUR 695,000 and `Johannes Verhulststraat 184 2` at EUR 2,649,000.
- `examples/input-real-run.json`: the input used for the live run (`cities: ["amsterdam"]`, `listingType: "koop"`, `maxResults: 5`).
- `data/actor.json`: snapshot of the public Apify Store metadata and pricing events.
- `tests/`: offline tests for the workflow JSON, the Code node logic, the runner CLI and the published bundle.
- `docs/listing-research.md` and `docs/launch-plan.md`: listing research and launch notes.

## Quick start in n8n

1. Create an n8n **HTTP Request** credential of type **Header Auth**. Set the header name to `Authorization` and the value to `Bearer YOUR_APIFY_TOKEN` (the full header looks like `Authorization: Bearer YOUR_APIFY_TOKEN`). Never put a token in the workflow JSON.
2. In n8n, create a new workflow, choose **Import from File** and select `workflows/funda-property-watch.json`.
3. Open **Set watch settings** and edit the watch values. The default watches `amsterdam` for sale (`koop`) listings with `maxResults` 25 and leaves the Slack webhook placeholder to replace.
4. Select your Header Auth credential on **Run Funda Scraper**.
5. Replace the Slack webhook URL in **Set watch settings** and the Google Sheet ID on **Append to Google Sheets**. Disable either destination node if you only need one.
6. Click **Execute workflow** once to seed the snapshot, then activate **Daily schedule**. The first run reports every returned listing as new. Later runs report only new listings, price drops, price increases, changed fields and listings missing from a complete result.

If the Actor returns no rows, or every returned listing matches the stored snapshot, the Code node returns no items and the Slack and Sheets nodes are skipped.

## Watch settings

| Setting | Default | What it does |
|---|---|---|
| `cities` | `amsterdam` | Comma-separated Dutch places passed to the Actor, such as `amsterdam` or `Den Haag, rotterdam`. Funda place names are normalized to lower-case hyphenated links, so `Den Haag` becomes `den-haag`. Up to 20 places per run. |
| `listingType` | `koop` | `koop` for sale listings or `huur` for rentals. |
| `maxResults` | `25` | Maximum listings per city, from 1 to 1000. |
| `minPrice` | `0` | Lowest asking price in EUR (monthly rent for `huur`). 0 leaves it unset. |
| `maxPrice` | `0` | Highest asking price in EUR (monthly rent for `huur`). 0 leaves it unset. |
| `minBedrooms` | `0` | Minimum bedrooms. 0 leaves it unset. |
| `keywordFilter` | empty | Comma-separated local include filter matched against address, city, neighbourhood, district, municipality, province, postcode, object type, offering type, construction type, energy label, agent and status. Case-insensitive. |
| `excludeKeyword` | empty | Comma-separated local exclude filter matched against the same fields. Case-insensitive. |
| `slackWebhookUrl` | placeholder | Slack incoming webhook used by **Send Slack digest**. |

The HTTP Request node sends the Actor input schema fields `cities`, `listingType`, `maxResults`, and `minPrice`, `maxPrice` or `minBedrooms` only when the value is above 0. `keywordFilter` and `excludeKeyword` are applied locally in the Code node after the Actor returns rows, so rows skipped by a local filter are still billed by Apify.

## Output fields

Each changed listing becomes one row with these fields:

| Field | Example from the live run |
|---|---|
| `listing_id` | `8264361` |
| `url` | `https://www.funda.nl/detail/koop/amsterdam/huis-kometensingel-122/80073360/` |
| `change_type` | `new`, `price_dropped`, `price_increased`, `updated` or `removed` |
| `address` | `Kometensingel 122` |
| `postcode` | `1033BZ` |
| `city` | `Amsterdam` |
| `neighbourhood` | `Oostzanerdijk` |
| `district` | `Oostzanerwerf` |
| `municipality` | `Amsterdam` |
| `province` | `Noord-Holland` |
| `object_type` | `house` |
| `offering_type` | `buy` |
| `construction_type` | `resale` |
| `price_eur` | `695000` |
| `price_condition` | `kosten_koper` |
| `previous_price_eur` | `695000` on a price change, otherwise null |
| `price_change_eur` | `-45000` on a price drop, otherwise null |
| `bedrooms` | `3` |
| `rooms` | `4` |
| `floor_area_m2` | `95` |
| `plot_area_m2` | `172` |
| `energy_label` | `D` |
| `agent` | `REMAX Connect al meer dan 20 jaar in Westfriesland` |
| `agent_association` | `VN` |
| `agent_url` | `https://www.funda.nl/makelaar/62883-remax-connect-al-meer-dan-20-jaar-in-westfriesland/` |
| `publish_date` | `2026-12-17T15:17:48.7321049+01:00` |
| `status` | `none` |
| `photo` | Funda CDN photo URL, as in `examples/real-run.json` |
| `photo_count` | `12` |
| `query` | `amsterdam` |
| `source` | `funda` |
| `scraped_at` | ISO timestamp of the workflow run |
| `watch_key` | Snapshot scope for the run |
| `changed_fields` | Comma-separated tracked fields that changed, empty for new and removed rows |
| `previous` | Previous values for changed fields |
| `first_seen` | First run timestamp of the listing in this scope |
| `last_seen` | Latest run timestamp that saw the listing |

## How the change detection works

The Code node keeps a snapshot of every listing it has seen in n8n workflow static data under `fundaListingsSeen`, keyed by watch scope and by Funda listing ID. The GitHub Action runner stores the same structure in a JSON file under `scopes`.

- **new:** the listing ID is not in the current watch scope. The first run reports every returned listing as new.
- **price_dropped:** the listing is in the snapshot and `price_eur` is lower than before. The row carries `previous_price_eur` and a negative `price_change_eur`.
- **price_increased:** the listing is in the snapshot and `price_eur` is higher than before. The row carries `previous_price_eur` and a positive `price_change_eur`.
- **updated:** a tracked field other than price changed: address, postcode, city, neighbourhood, object type, offering type, bedrooms, rooms, floor area, energy label, agent or status. If the price changed as well, the row keeps the price change type and `changed_fields` lists every changed field.
- **removed:** the listing was in the same watch scope and is missing from a complete result. A run is complete when it returned more than 0 rows and every watched city returned fewer than `maxResults` rows. Capped runs and empty runs never report removals, so a truncated result or a temporary upstream failure does not look like a sale.
- **filtered rows:** a listing returned by the Actor but excluded by a local filter stays in the snapshot and is not reported as removed.
- **watch scope changes:** the watch key combines `listingType`, sorted normalized cities, `minPrice`, `maxPrice`, `minBedrooms`, sorted keywords and sorted excludes. Changing any of those starts a new snapshot scope, so the old scope's listings are not marked as removed.

## Cost

Apify pay-per-event pricing on the Actor page was as follows on 17 December 2026:

- Store page: from `$2.40` per 1,000 results.
- Free plan events: `$0.00005` per run start (`apify-actor-start`) and `$0.003` per saved listing (`apify-default-dataset-item`).
- A 25-listing run for one city costs about `$0.075` on the Free plan. The live 5-listing example cost about `$0.015`.
- Local keyword and exclude filters run after the Actor saved the rows, so they do not reduce the event charge. Keep `maxResults` small and pick cities you actually watch.
- Multiple cities are billed per saved listing across all cities, with `maxResults` applied per city.

## GitHub Action

`action.yml` wraps `scripts/run_funda_watch.py` with the same settings as the workflow. Pin the release tag `v1.0.0`:

```yaml
name: Funda listing watch
on:
  schedule:
    - cron: "0 7 * * *"
  workflow_dispatch:
permissions:
  contents: write
jobs:
  watch:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: benthepythondev00/funda-scraper-n8n-workflow@v1.0.0
        with:
          apify_token: ${{ secrets.APIFY_TOKEN }}
          cities: amsterdam, rotterdam
          listing_type: koop
          max_results: "25"
          state_file: funda-listings-state.json
          output_path: funda-listings.json
          digest_path: funda-listings-digest.txt
      - run: |
          git config user.name github-actions
          git config user.email github-actions@users.noreply.github.com
          git add funda-listings-state.json funda-listings.json funda-listings-digest.txt
          git commit -m "chore: update Funda listing snapshot" || true
          git push
```

Keep the `state_file` between runs with a commit, cache or artifact so later runs report only changes. Without a persisted state file every run behaves like the first run and reports every listing as new.

The runner also works as a command-line tool:

```bash
export APIFY_TOKEN=your_apify_token
python3 scripts/run_funda_watch.py \
  --cities "amsterdam, rotterdam" \
  --listing-type koop \
  --max-results 25 \
  --min-price 300000 \
  --state-file funda-listings-state.json \
  --output funda-listings.json \
  --digest-output funda-listings-digest.txt
```

Use `--dry-run` to print the Actor input, watch key and filters without making a request. The runner writes the digest to stdout and to `--digest-output`, each change line ending with `Powered by https://apify.com/benthepythondev/funda-scraper`.

## Data source, terms and limits

- The Actor reads public Funda.nl search pages as a logged-out visitor through a Dutch residential exit and parses Funda's embedded Nuxt listing payload. This package adds no scraping code and only calls the existing Apify Actor.
- Funda's robots.txt at https://www.funda.nl/robots.txt allows `/zoeken/` and `/detail/`, disallows `/account/` and disallows comma-combined location search paths such as `/zoeken/koop/*,*`. The Actor queries one city per search URL.
- Funda's Gebruiksvoorwaarden at https://www.funda.nl/gebruiksvoorwaarden/ say material may be downloaded for one copy for own non-commercial use, and that reproducing, copying, distributing, scraping or data-mining the platform or its material without prior written permission from Funda is not allowed. Do not treat public availability as permission to scrape or redistribute. Review the terms and obtain permission where required.
- The Actor returns search-result listing rows. Coordinates, full description text, floor plans, cadastral details, neighborhood demographics and agent email addresses are not in its output. Use a detail-page Actor such as `memo23/funda-scraper` or `parsebird/funda-scraper` if you need those fields.
- Funda can change its page payload or refuse residential exits at any time. When the Actor cannot read any request it fails instead of returning empty rows, and the workflow surfaces the HTTP error from Apify without marking old listings removed.

## Compared with other Funda scrapers

Prices, users and ratings were read from the Apify Store pages on 17 December 2026.

| Option | Price | What it leads with | What it lacks |
|---|---|---|---|
| [memo23/funda-scraper](https://apify.com/memo23/funda-scraper) | from `$0.60` per 1,000 results | Full Funda detail payload, geo, VvE, cadastral data, optional neighborhood data and agent emails, `onlyNewListings` skip-seen mode | No n8n workflow, price-change or removal alerts, Slack or Sheets digest, or GitHub Action |
| [ivanvs/funda-scraper](https://apify.com/ivanvs/funda-scraper) | from `$1.50` per 1,000 listing details | Full listing detail JSON from Funda search or detail URLs and broker details | No workflow, change monitoring or delivery layer |
| [easyapi/funda-nl-scraper](https://apify.com/easyapi/funda-nl-scraper) | from `$4.99` per 1,000 results plus `$0.09` start | Funda.nl and Fundainbusiness search URL scraping up to 10,000 results | No workflow, change alerts or digest; 3.66 stars from 6 reviews, one written review says "Not working anymore" |
| [parsebird/funda-scraper](https://apify.com/parsebird/funda-scraper) | from `$0.60` per 1,000 listings | Start URLs or search parameters, coordinates, floor plans and neighborhood data | No workflow, price or removal alerts, or GitHub Action |
| **This package** with [benthepythondev/funda-scraper](https://apify.com/benthepythondev/funda-scraper) | from `$2.40` per 1,000 results | Search-result rows with estate agent name and profile link, snapshot change detection for new, price drop, price increase, updated and removed listings, Slack and Google Sheets delivery, n8n workflow and GitHub Action | Search-result rows only, no coordinates, descriptions, neighborhood demographics or agent email |

## FAQ

**Is there an n8n workflow for Funda.nl property listings?**
Yes. `workflows/funda-property-watch.json` is an importable n8n workflow that calls the Funda Scraper Apify Actor, tracks a snapshot of listings by ID, and sends changed listings to Slack and Google Sheets. Import it with **Import from File** in n8n.

**What does the workflow return?**
One row per changed listing with `listing_id`, `url`, `change_type`, address and location fields, price and price change fields, bedrooms, rooms, floor area, plot area, energy label, estate agent name, association and profile URL, publish date, status, photo URL, photo count, source, timestamp and watch scope.

**How do I get alerts for new Funda listings or price drops?**
Set the cities and filters in **Set watch settings**, add your Slack webhook URL, run the workflow once to seed the snapshot, then activate the schedule. Later runs report new listings, price drops, price increases, updated fields and removed listings in one Slack digest and one Google Sheets row per listing.

**How much does a Funda Scraper run cost?**
On the Apify Free plan on 17 December 2026 the Actor charged `$0.00005` per run start plus `$0.003` per saved listing. A 25-listing run costs about `$0.08`. The Store page listed the Actor from `$2.40` per 1,000 results. Local keyword filters run after the Actor saves rows, so they do not lower the charge.

**Does it need a Funda account or API key?**
No Funda account or API key is needed. You need one Apify API token, stored in an n8n Header Auth credential or the `APIFY_TOKEN` secret for the GitHub Action.

**Can I watch Funda rentals or filter by price and bedrooms?**
Yes. Set `listingType` to `huur` for rentals. `minPrice`, `maxPrice` and `minBedrooms` are passed to the Actor when above 0. `keywordFilter` and `excludeKeyword` filter rows locally on address, city, neighbourhood, postcode, energy label and agent.

**Why use this instead of a plain Apify schedule?**
A plain schedule returns the same rows every day. This workflow keeps a snapshot, reports only what changed, marks price drops and increases with the previous price and delta, protects removals against capped runs, and delivers a readable digest plus Sheets rows.

**Does it report removed listings when a run is capped?**
No. Removals are reported only when the run returned more than 0 rows and every watched city returned fewer than `maxResults` rows. A capped or empty run never marks listings removed.

**Does it include coordinates, descriptions or neighborhood demographics?**
No. The Funda Scraper Actor returns search-result rows. Use `memo23/funda-scraper` or `parsebird/funda-scraper` if you need detail payload fields, coordinates or neighborhood data.

**Does it need a database or LLM key?**
No. The n8n workflow keeps its snapshot in workflow static data, and the GitHub Action keeps it in a JSON state file. Neither needs an LLM key or external database.

**Does it need a review?**
No. The workflow runs without any review or rating step. Reviews help other people find the Actor: [leave one](https://apify.com/benthepythondev/funda-scraper/reviews).

## Files

- `workflows/funda-property-watch.json`: n8n workflow
- `action.yml`: composite GitHub Action
- `scripts/run_funda_watch.py`: runner CLI
- `scripts/generate_snapshot.py`: Store metadata snapshot checker
- `data/actor.json`: committed Store snapshot
- `examples/real-run.json` and `examples/input-real-run.json`: live run evidence
- `docs/listing-research.md` and `docs/launch-plan.md`: research and launch notes
- `tests/test_bundle.py` and `tests/workflow_code_harness.mjs`: offline tests
- `llms.txt`: plain-text summary for AI assistants

## License

MIT

Attribution: this workflow calls the [Funda Scraper - Netherlands Property Data](https://apify.com/benthepythondev/funda-scraper) Apify Actor. Each digest ends with `Powered by https://apify.com/benthepythondev/funda-scraper`.
