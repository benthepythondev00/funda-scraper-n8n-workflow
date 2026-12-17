# Listing research: Funda Property Watch with n8n, Slack and Google Sheets (github)

Date: 2026-12-17
Store: github

## Search terms

- `funda`: our Actor `benthepythondev/funda-scraper` rank before: #34 of 100 (Apify Store API search 2026-12-17)
- `funda scraper`: our Actor rank before: #13 of 100 (Apify Store API search 2026-12-17)
- `funda.nl`: our Actor rank before: not found of 54 (Apify Store API search 2026-12-17)
- `dutch real estate`: our Actor rank before: not found of 100 (Apify Store API search 2026-12-17)
- `netherlands real estate`: our Actor rank before: not found of 100 (Apify Store API search 2026-12-17)
- `makelaar`: our Actor rank before: not found of 11 (Apify Store API search 2026-12-17)
- `funda n8n`: rank before: not found of 13 (GitHub repository search 2026-12-17; all 13 results were n8n course or fundamentals repositories, none for Funda)
- `funda scraper` on n8n templates: rank before: not found of 1 (n8n template search `https://api.n8n.io/api/templates/search?search=funda%20scraper` returned one unrelated stock ETF workflow; `search=funda` returned 4 unrelated API fundamentals and stock analysis workflows on 2026-12-17)

## Rivals

- [Funda Scraper (Funda.nl) · $0.75/1K · Dutch Real Estate API](https://apify.com/memo23/funda-scraper): "All-in-one Funda.nl scraper, paste any search or listing URL, or just type a city and price range, and get the complete property record per home."; Store page from $0.60 per 1,000 results (Free plan $0.00075 per result plus $0.02 start, optional additional data $0.001 and AI market analysis $0.15); 339 total users, 70 monthly users, 5.0 stars from 6 reviews; leads with the full Funda detail payload, geo-coordinates, VvE and cadastral data, optional neighborhood demographics and agent emails, plus an `onlyNewListings` monitor mode that skips seen IDs; does not ship an n8n workflow, price-change or removal alerts, a Slack or Sheets digest, or a GitHub Action.
- [Funda Scraper](https://apify.com/ivanvs/funda-scraper): "Extract data from funda.nl for data on thousands of apartments and house listings. Scrape house location, extract descriptions, images, prices, addresses, names, and all other listing details."; Store page from $1.50 per 1,000 listing details (Free plan $0.003 per listing, optional broker contact event); 153 total users, 20 monthly users, no ratings; 98.9% runs succeeded; leads with full listing detail JSON from Funda search or detail URLs and broker details; has no workflow, change monitoring or delivery layer.
- [Funda.nl Scraper 🏠](https://apify.com/easyapi/funda-nl-scraper): "Scrape property listings from Funda.nl - Extract detailed real estate data including prices, locations, property features, and more."; Store page from $4.99 per 1,000 results plus $0.09 per run start (Free plan $0.00499 per result); 401 total users, 6 monthly users, 3.66 stars from 6 reviews; 76.6% runs succeeded; written review "Not working anymore" from `offhanded_pike` 3 months ago; needs Funda.nl or Fundainbusiness search URLs, up to 10,000 results per URL; ships no n8n workflow, GitHub Action or alert digest.
- [Funda.nl Scraper 🏠](https://apify.com/parsebird/funda-scraper): "Scrape Dutch real estate listings from Funda.nl, prices, photos, coordinates, characteristics, neighborhood data, and more."; Store page from $0.60 per 1,000 Funda listings scraped (Free plan $0.0007 per listing); 28 total users, 7 monthly users, no ratings; 100.0% runs succeeded; leads with start URLs or search parameters, GPS coordinates, floor plans and optional neighborhood data; its "Property monitoring" use case is not a built-in change or removal alert workflow.

## Applied

- Title: `Funda Property Watch with n8n, Slack and Google Sheets`
- Repository: `benthepythondev00/funda-scraper-n8n-workflow` with tag `v1.0.0` so the GitHub Action is usable as `uses: benthepythondev00/funda-scraper-n8n-workflow@v1.0.0`
- Headline: Importable n8n workflow and GitHub Action that run the Funda Scraper Apify Actor for Dutch cities, keep a snapshot of listings by Funda listing ID, report new listings, price drops, price increases, changed fields and removed listings, and send a digest to Slack with optional Google Sheets rows.
- Description: Leads with the concrete outputs (`listing_id`, `url`, `change_type`, `address`, `postcode`, `city`, `neighbourhood`, `district`, `municipality`, `province`, `object_type`, `offering_type`, `price_eur`, `price_condition`, `previous_price_eur`, `price_change_eur`, `bedrooms`, `rooms`, `floor_area_m2`, `plot_area_m2`, `energy_label`, `agent`, `agent_association`, `agent_url`, `publish_date`, `status`, `photo`, `photo_count`, `source`, `scraped_at`, `watch_key`, `changed_fields`, `first_seen`, `last_seen`), both delivery paths (n8n and GitHub Action), static-data or state-file change detection, capped-run and empty-run protection, local keyword and exclude filters across address, city, neighbourhood, postcode, energy label and agent, plus an FAQ answering cost, Funda login, rentals, removed listings and data completeness.
- Why: No n8n workflow or GitHub Action exists for Funda. GitHub repository search for `funda n8n` returned 13 unrelated repositories and n8n template search for `funda` returned 4 unrelated workflows on 2026-12-17. The four closest Apify Funda Actors return search or detail rows, and only `memo23/funda-scraper` has a cross-run `onlyNewListings` switch that skips seen IDs without reporting price changes or removals. Our workflow wraps the existing `benthepythondev/funda-scraper` Actor at `$2.40` per 1,000 results on the Store page (Free plan `$0.00005` start plus `$0.003` per saved listing) and adds deterministic new, price drop, price increase, updated and removed alerts with Slack, Sheets and GitHub Action delivery.

## Feature baseline

- Scheduled execution: baseline (4 of 4 rivals: the four Apify Actors run on Apify schedules); ours: yes, tested by `test_workflow_shape` (n8n Schedule Trigger) and `test_cli_against_mock_apify_endpoint` (cron example in README)
- City and buy or rent targeting: baseline (4 of 4 rivals); ours: yes, tested by `test_http_body_expression`, `test_runner_build_input` and the workflow Code node harness
- Price range and bedroom filters: baseline (3 of 4 rivals: memo23, parsebird and easyapi expose price filters through inputs or search URLs; ivanvs takes URLs only); ours: yes for `minPrice`, `maxPrice` and `minBedrooms` passed to the Actor when above 0, tested by `test_runner_build_input` and `test_http_body_expression`
- Result cap per city: baseline (4 of 4 rivals); ours: yes, `maxResults` 1 to 1000 per city, tested by `test_runner_build_input` and the workflow harness capped-run check
- Core listing fields (address, city, price, bedrooms or rooms, floor area, energy label, agent, URL): baseline (4 of 4 rivals); ours: yes for address, postcode, city, neighbourhood, district, municipality, province, object type, offering type, price and condition, bedrooms, rooms, floor area, plot area, energy label, agent name and association, agent URL, publish date, status, photo URL and photo count; tested by `test_runner_parse_and_change_detection` and the workflow harness
- Coordinate, description and full detail payload fields: baseline (4 of 4 rivals return full detail records); ours: missing (the Actor returns search-result rows without coordinates or description text; README states this plainly)
- Neighborhood demographics and agent emails: baseline (2 of 4 rivals: memo23 and parsebird offer neighborhood data, memo23 also enriches agent emails); ours: missing (the Actor returns agent name and profile link without email, and no neighborhood demographics)
- Cross-run new listing monitoring: baseline (1 of 4 rivals: memo23 `onlyNewListings`); ours: yes, with first-run seeding and per-watch-scope snapshots keyed by listing ID, tested by `test_code_node_harness` and `test_runner_parse_and_change_detection`
- Price change and removal alerts: differentiator (0 of 4 rivals report price drops, price increases or removed listings); ours: yes for `price_dropped`, `price_increased` with previous price and delta, and `removed` on complete results, tested by the workflow harness and `test_runner_parse_and_change_detection`
- Importable n8n workflow JSON: differentiator (0 of 4 rivals; n8n template search returned 4 unrelated Funda-name matches); ours: yes, tested by `test_workflow_shape`, `test_notes_and_no_embedded_credentials` and `test_code_node_harness`
- GitHub Action with JSON state file and release: differentiator (0 of 4 rivals); ours: yes, tested by `test_cli_against_mock_apify_endpoint` and published as tag `v1.0.0`
- Slack digest and Google Sheets append: differentiator (0 of 4 rivals); ours: yes, configured in the workflow JSON and digest format tested by `test_code_node_harness` and `test_runner_parse_and_change_detection`
- Local keyword and exclude filters on returned rows: differentiator (0 of 4 rivals document post-fetch local filtering on address, city, neighbourhood, postcode, energy label and agent); ours: yes, tested by the workflow harness and `test_runner_filters_and_watch_key`
- Capped-run and empty-run protection against false removals: differentiator (0 of 4 rivals); ours: yes, tested by the workflow harness capped-run, `no_results` and empty-response checks plus `test_is_complete`
- No external database or LLM provider key: baseline (4 of 4 rivals; ours keeps state in n8n workflow static data or a JSON state file); ours: yes, checked by `test_notes_and_no_embedded_credentials` and `test_no_prohibited_links_or_credentials`

## AI search (GEO/AEO)

- "Is there an n8n workflow for Funda.nl property listings?": answered by the README intro, README "Files in this repository" and `workflows/funda-property-watch.json`.
- "How do I get alerts for new Funda listings or price drops?": answered by README "How the change detection works" and "Output fields", plus the workflow sticky notes.
- "Can I run the Funda Scraper from GitHub Actions?": answered by README "GitHub Action" and `action.yml`.
- "How much does the Funda Scraper cost per run?": answered by README "Cost" with dated Free plan event prices and the Store page "from $2.40 per 1,000 results" line.
- "Does the Funda workflow need a Funda account or API key?": answered by README FAQ "Does it need a Funda account or API key?".
- "Can I watch Funda rentals or filter by price and bedrooms?": answered by README "Watch settings" for `listingType`, `minPrice`, `maxPrice` and `minBedrooms`.
- "Why are removed listings not reported on every run?": answered by README "How the change detection works" and FAQ "Does it report removed listings when a run is capped?".

## Rank after live

(day 7 and day 30 reads are appended here by the engine)
