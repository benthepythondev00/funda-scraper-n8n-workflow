#!/usr/bin/env python3
"""Offline tests for the Funda Property Watch n8n workflow, GitHub Action runner and bundle."""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW_PATH = ROOT / "workflows" / "funda-property-watch.json"
ACTOR_URL = "https://apify.com/benthepythondev/funda-scraper"
RUNNER_PATH = ROOT / "scripts" / "run_funda_watch.py"
REAL_ROWS = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
PROHIBITED = (
    "github.io",
    "stripe.com",
    "gumroad.com",
    "rapidapi.com",
    "paypal.com",
    "lemonsqueezy",
    "apify_api_",
)


def load_runner():
    spec = importlib.util.spec_from_file_location("run_funda_watch", RUNNER_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


class WorkflowBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = json.loads(WORKFLOW_PATH.read_text(encoding="utf-8"))
        cls.nodes = {node["name"]: node for node in cls.workflow["nodes"]}
        cls.runner = load_runner()

    def test_workflow_shape(self):
        self.assertEqual(self.workflow["name"], "Watch Funda listings with Slack and Google Sheets")
        self.assertFalse(self.workflow["active"])
        self.assertEqual(self.workflow["settings"]["executionOrder"], "v1")
        self.assertEqual(self.workflow["versionId"], "funda-property-watch-v1")
        expected = {
            "Daily schedule",
            "Set watch settings",
            "Run Funda Scraper",
            "Compare listing snapshot",
            "Send Slack digest",
            "Split listing rows",
            "Append to Google Sheets",
        }
        self.assertTrue(expected.issubset(self.nodes))
        self.assertEqual(
            self.workflow["connections"]["Daily schedule"]["main"][0][0]["node"],
            "Set watch settings",
        )
        self.assertEqual(
            self.workflow["connections"]["Set watch settings"]["main"][0][0]["node"],
            "Run Funda Scraper",
        )
        self.assertEqual(
            self.workflow["connections"]["Run Funda Scraper"]["main"][0][0]["node"],
            "Compare listing snapshot",
        )
        targets = [
            row["node"]
            for row in self.workflow["connections"]["Compare listing snapshot"]["main"][0]
        ]
        self.assertEqual(targets, ["Send Slack digest", "Split listing rows"])
        self.assertEqual(
            self.workflow["connections"]["Split listing rows"]["main"][0][0]["node"],
            "Append to Google Sheets",
        )

    def test_notes_and_no_embedded_credentials(self):
        notes = [node for node in self.workflow["nodes"] if node["type"] == "n8n-nodes-base.stickyNote"]
        self.assertGreaterEqual(len(notes), 4)
        all_text = json.dumps(self.workflow)
        self.assertIn(ACTOR_URL, all_text)
        self.assertNotIn('"credentials"', all_text)
        self.assertNotIn("apify_api_", all_text)
        self.assertIn("Authorization: Bearer YOUR_APIFY_TOKEN", all_text)
        self.assertIn("fundaListingsSeen", all_text)
        self.assertIn("Gebruiksvoorwaarden", all_text)
        for node in self.workflow["nodes"]:
            self.assertIn("position", node)
            self.assertIn("typeVersion", node)

    def test_set_node_matches_defaults(self):
        assignments = {
            row["name"]: row
            for row in self.nodes["Set watch settings"]["parameters"]["assignments"]["assignments"]
        }
        expected = {
            "cities": "string",
            "listingType": "string",
            "maxResults": "number",
            "minPrice": "number",
            "maxPrice": "number",
            "minBedrooms": "number",
            "keywordFilter": "string",
            "excludeKeyword": "string",
            "slackWebhookUrl": "string",
        }
        for name, value_type in expected.items():
            self.assertIn(name, assignments)
            self.assertEqual(assignments[name]["type"], value_type)
        self.assertEqual(assignments["cities"]["value"], "amsterdam")
        self.assertEqual(assignments["listingType"]["value"], "koop")
        self.assertEqual(assignments["maxResults"]["value"], 25)
        self.assertEqual(assignments["minPrice"]["value"], 0)
        self.assertEqual(assignments["maxPrice"]["value"], 0)
        self.assertEqual(assignments["minBedrooms"]["value"], 0)
        self.assertEqual(assignments["keywordFilter"]["value"], "")
        self.assertEqual(assignments["excludeKeyword"]["value"], "")

    def test_http_node_maps_inputs_to_actor(self):
        params = self.nodes["Run Funda Scraper"]["parameters"]
        self.assertEqual(
            params["url"],
            "https://api.apify.com/v2/acts/benthepythondev~funda-scraper/run-sync-get-dataset-items",
        )
        self.assertEqual(params["method"], "POST")
        self.assertEqual(params["authentication"], "genericCredentialType")
        self.assertEqual(params["genericAuthType"], "httpHeaderAuth")
        body = params["body"]
        self.assertTrue(body.startswith("={{ JSON.stringify(Object.assign("))
        for field in ("cities", "listingType", "maxResults", "minPrice", "maxPrice", "minBedrooms"):
            self.assertIn(field, body)

    def test_http_body_expression(self):
        body = self.nodes["Run Funda Scraper"]["parameters"]["body"]
        expression = body[3:-2]
        cases = [
            (
                {"cities": "amsterdam, Den Haag", "listingType": "huur", "maxResults": 10, "minPrice": 300000, "maxPrice": 0, "minBedrooms": 2},
                {"cities": ["amsterdam", "Den Haag"], "listingType": "huur", "maxResults": 10, "minPrice": 300000, "minBedrooms": 2},
            ),
            (
                {"cities": "", "listingType": "rent", "maxResults": 0, "minPrice": 0, "maxPrice": 0, "minBedrooms": 0},
                {"cities": ["amsterdam"], "listingType": "huur", "maxResults": 25},
            ),
            (
                {"cities": "rotterdam", "listingType": "buy", "maxResults": 5000, "minPrice": 0, "maxPrice": 450000, "minBedrooms": 0},
                {"cities": ["rotterdam"], "listingType": "koop", "maxResults": 1000, "maxPrice": 450000},
            ),
        ]
        script = (
            "const expr = process.argv[1];"
            "const cases = JSON.parse(process.argv[2]);"
            "const fn = new Function('$json', 'return (' + expr + ')');"
            "console.log(JSON.stringify(cases.map((c) => JSON.parse(fn(c[0])))));"
        )
        proc = subprocess.run(
            ["node", "-e", script, expression, json.dumps(cases)],
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        self.assertEqual(json.loads(proc.stdout), [case[1] for case in cases])

    def test_code_node_harness(self):
        proc = subprocess.run(
            ["node", str(ROOT / "tests" / "workflow_code_harness.mjs")],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        self.assertIn("all checks passed", proc.stdout)

    def test_runner_build_input(self):
        self.assertEqual(
            self.runner.build_input(),
            {"cities": ["amsterdam"], "listingType": "koop", "maxResults": 25},
        )
        payload = self.runner.build_input(
            cities="Den Haag, rotterdam; den-haag",
            listing_type="rent",
            max_results=50,
            min_price=300000,
            max_price=650000,
            min_bedrooms=2,
        )
        self.assertEqual(payload, {
            "cities": ["Den Haag", "rotterdam"],
            "listingType": "huur",
            "maxResults": 50,
            "minPrice": 300000,
            "maxPrice": 650000,
            "minBedrooms": 2,
        })
        for kwargs in (
            {"listing_type": "lease"},
            {"max_results": 0},
            {"max_results": 1001},
            {"min_price": -1},
            {"min_price": 500000, "max_price": 400000},
            {"min_bedrooms": 51},
            {"cities": ",".join(f"city{i}" for i in range(21))},
            {"cities": "!!!"},
        ):
            with self.assertRaises(ValueError):
                self.runner.build_input(**kwargs)

    def test_runner_filters_and_watch_key(self):
        payload = self.runner.build_input(cities="Den Haag, amsterdam", listing_type="koop", max_results=25)
        filters = self.runner.build_filters(keyword_filter="Gracht, tuin, gracht", exclude_keyword="parkeren")
        self.assertEqual(filters, {"keyword_filter": "Gracht, tuin", "exclude_keyword": "parkeren"})
        key = self.runner.watch_key(payload, filters)
        self.assertEqual(key, "listing:koop|cities:amsterdam,den-haag|min:0|max:0|beds:0|kw:gracht,tuin|ex:parkeren")
        reordered = self.runner.build_input(cities="amsterdam, den-haag", listing_type="koop", max_results=25)
        self.assertEqual(self.runner.watch_key(reordered, filters), key)
        changed = self.runner.build_input(cities="amsterdam, den-haag", listing_type="koop", max_results=25, min_price=400000)
        self.assertNotEqual(self.runner.watch_key(changed, filters), key)
        with self.assertRaises(ValueError):
            self.runner.build_filters(keyword_filter="x" * 81)

    def test_runner_parse_and_change_detection(self):
        key = "listing:koop|cities:amsterdam|min:0|max:0|beds:0|kw:|ex:"
        listings = self.runner.parse_listings(REAL_ROWS, key, "2026-12-17T12:00:00Z")
        self.assertEqual(len(listings), 5)
        first = next(row for row in listings if row["listing_id"] == "8264361")
        self.assertEqual(first["address"], "Kometensingel 122")
        self.assertEqual(first["price_eur"], 695000)
        self.assertEqual(first["postcode"], "1033BZ")
        self.assertEqual(first["agent_association"], "VN")
        self.assertEqual(first["source"], "funda")

        state = {"scopes": {}}
        changes, state = self.runner.detect_changes(
            listings, state, watch=key, raw_count=5,
            raw_ids={row["listing_id"] for row in listings}, complete=True,
        )
        self.assertEqual(len(changes), 5)
        self.assertEqual(self.runner.change_counts(changes)["new"], 5)
        digest = self.runner.format_digest(changes)
        self.assertIn("Funda listing update: 5 new", digest)
        self.assertIn("Kometensingel 122, Amsterdam (new)", digest)
        self.assertIn("asking € 695,000 kosten_koper | 3 bed | 95 m² | € 7,316/m² | energy D | house | buy | 1033BZ", digest)
        self.assertIn(f"Powered by {ACTOR_URL}", digest)

        changes, state = self.runner.detect_changes(
            listings, state, watch=key, raw_count=5,
            raw_ids={row["listing_id"] for row in listings}, complete=True,
        )
        self.assertEqual(changes, [])

        dropped = [dict(row) for row in listings]
        for row in dropped:
            if row["listing_id"] == "8264361":
                row["price_eur"] = 650000
        changes, state = self.runner.detect_changes(
            dropped, state, watch=key, raw_count=5,
            raw_ids={row["listing_id"] for row in dropped}, complete=True,
        )
        self.assertEqual(len(changes), 1)
        change = changes[0]
        self.assertEqual(change["change_type"], "price_dropped")
        self.assertEqual(change["previous_price_eur"], 695000)
        self.assertEqual(change["price_change_eur"], -45000)
        self.assertIn("price: € 695,000 -> € 650,000 (-€ 45,000)", self.runner.format_digest(changes))

        subset = [row for row in dropped if row["listing_id"] != "8262486"]
        changes, state = self.runner.detect_changes(
            subset, state, watch=key, raw_count=4,
            raw_ids={row["listing_id"] for row in subset}, complete=True,
        )
        self.assertEqual([item["change_type"] for item in changes], ["removed"])
        self.assertEqual(changes[0]["listing_id"], "8262486")
        self.assertNotIn("8262486", state["scopes"][key])

        changes, state = self.runner.detect_changes(
            subset[:2], state, watch=key, raw_count=2,
            raw_ids={row["listing_id"] for row in subset[:2]}, complete=False,
        )
        self.assertEqual(changes, [])

        filtered = [row for row in listings if self.runner.matches_filters(row, {"keyword_filter": "REMAX"})]
        self.assertEqual([row["listing_id"] for row in filtered], ["8264361"])

    def test_is_complete(self):
        rows = self.runner.valid_rows(REAL_ROWS)
        self.assertTrue(self.runner.is_complete(rows, places=["amsterdam"], max_results=25))
        self.assertFalse(self.runner.is_complete(rows, places=["amsterdam"], max_results=5))
        self.assertFalse(self.runner.is_complete([], places=["amsterdam"], max_results=25))
        self.assertTrue(self.runner.is_complete(rows[:3], places=["amsterdam", "rotterdam"], max_results=25))
        self.assertFalse(self.runner.is_complete(rows[:3], places=["amsterdam", "rotterdam"], max_results=3))

    def test_cli_dry_run(self):
        proc = subprocess.run(
            [
                sys.executable, str(RUNNER_PATH), "--dry-run",
                "--cities", "Den Haag, rotterdam",
                "--listing-type", "huur",
                "--max-results", "10",
                "--min-price", "500",
                "--max-price", "2000",
                "--min-bedrooms", "1",
                "--keyword-filter", "gracht, tuin",
                "--exclude-keyword", "parkeren",
                "--state-file", "funda-state.json",
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["input"], {
            "cities": ["Den Haag", "rotterdam"],
            "listingType": "huur",
            "maxResults": 10,
            "minPrice": 500,
            "maxPrice": 2000,
            "minBedrooms": 1,
        })
        self.assertEqual(payload["watch_key"], "listing:huur|cities:den-haag,rotterdam|min:500|max:2000|beds:1|kw:gracht,tuin|ex:parkeren")
        self.assertEqual(payload["state_file"], "funda-state.json")
        self.assertEqual(payload["filters"], {"keyword_filter": "gracht, tuin", "exclude_keyword": "parkeren"})

        proc = subprocess.run(
            [sys.executable, str(RUNNER_PATH), "--dry-run", "--max-results", "0"],
            cwd=ROOT, text=True, capture_output=True, timeout=60,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn("Invalid input", proc.stderr)

    def test_cli_against_mock_apify_endpoint(self):
        captured: list[dict] = []
        responses: list[tuple[int, object]] = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length).decode("utf-8")
                captured.append({
                    "path": self.path,
                    "authorization": self.headers.get("Authorization"),
                    "body": json.loads(raw) if raw else None,
                    "probe": self.headers.get("X-IE-Probe"),
                })
                status, payload = responses.pop(0) if responses else (200, [])
                body = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                return

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        endpoint = f"http://127.0.0.1:{server.server_port}/run-sync"
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = pathlib.Path(tmp)
                state_file = tmp_path / "state.json"
                output_file = tmp_path / "out.json"
                digest_file = tmp_path / "digest.txt"
                github_file = tmp_path / "github.txt"
                base_args = [
                    sys.executable, str(RUNNER_PATH),
                    "--token", "test-token",
                    "--endpoint", endpoint,
                    "--cities", "amsterdam",
                    "--listing-type", "koop",
                    "--max-results", "25",
                    "--state-file", str(state_file),
                    "--output", str(output_file),
                    "--digest-output", str(digest_file),
                    "--github-output", str(github_file),
                    "--now", "2026-12-17T12:00:00Z",
                ]

                responses.append((200, REAL_ROWS))
                proc = subprocess.run(base_args, cwd=ROOT, text=True, capture_output=True, timeout=60)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(captured[0]["authorization"], "Bearer test-token")
                self.assertIn("timeout=300&format=json&clean=true", captured[0]["path"])
                self.assertEqual(captured[0]["body"], {"cities": ["amsterdam"], "listingType": "koop", "maxResults": 25})
                self.assertIsNone(captured[0]["probe"])
                rows = json.loads(output_file.read_text(encoding="utf-8"))
                self.assertEqual(len(rows), 5)
                self.assertEqual(rows[0]["change_type"], "new")
                self.assertIn("Funda listing update: 5 new", digest_file.read_text(encoding="utf-8"))
                gh = github_file.read_text(encoding="utf-8")
                self.assertIn("count=5", gh)
                self.assertIn("new_count=5", gh)
                self.assertIn("digest<<FUNDA_EOF", gh)
                self.assertIn("watch_key=listing:koop|cities:amsterdam", gh)
                self.assertEqual(len(json.loads(state_file.read_text(encoding="utf-8"))["scopes"]), 1)

                modified = json.loads(json.dumps(REAL_ROWS))
                modified[0]["price"] = 650000
                modified.pop()
                responses.append((200, modified))
                proc = subprocess.run(base_args, cwd=ROOT, text=True, capture_output=True, timeout=60)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                rows = json.loads(output_file.read_text(encoding="utf-8"))
                self.assertEqual(sorted(row["change_type"] for row in rows), ["price_dropped", "removed"])
                self.assertIn("1 price drop, 1 removed", proc.stdout)
                self.assertIn("price: € 695,000 -> € 650,000 (-€ 45,000)", proc.stdout)

                responses.append((500, {"error": "boom"}))
                proc = subprocess.run(base_args, cwd=ROOT, text=True, capture_output=True, timeout=60)
                self.assertEqual(proc.returncode, 1)
                self.assertIn("HTTP 500", proc.stderr)
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_requires_token(self):
        env = dict(os.environ)
        env.pop("APIFY_TOKEN", None)
        env.pop("FUNDA_APIFY_TOKEN", None)
        proc = subprocess.run(
            [sys.executable, str(RUNNER_PATH), "--cities", "amsterdam"],
            cwd=ROOT, text=True, capture_output=True, timeout=60, env=env,
        )
        self.assertEqual(proc.returncode, 2)
        self.assertIn("APIFY_TOKEN", proc.stderr)

    def test_committed_real_run_and_snapshot(self):
        self.assertEqual(len(REAL_ROWS), 5)
        ids = {str(row["id"]) for row in REAL_ROWS}
        self.assertIn("8264361", ids)
        row = next(row for row in REAL_ROWS if str(row["id"]) == "8264361")
        self.assertEqual(row["address"], "Kometensingel 122")
        self.assertEqual(row["price"], 695000)
        input_row = json.loads((ROOT / "examples" / "input-real-run.json").read_text(encoding="utf-8"))
        self.assertEqual(input_row, {"cities": ["amsterdam"], "listingType": "koop", "maxResults": 5})
        snapshot = json.loads((ROOT / "data" / "actor.json").read_text(encoding="utf-8"))
        self.assertEqual(snapshot["actor"], "benthepythondev/funda-scraper")
        self.assertEqual(snapshot["actor_id"], "j3xyqcq0kSS6Nozsf")
        self.assertEqual(snapshot["store_url"], ACTOR_URL)
        prices = {event["event"]: event["price_usd"] for event in snapshot["pricing_events"]}
        self.assertEqual(prices["apify-actor-start"], 0.00005)
        self.assertEqual(prices["apify-default-dataset-item"], 0.003)

    def test_docs_and_metadata(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for needle in (
            "Funda Property Watch",
            ACTOR_URL,
            "Import from File",
            "Authorization: Bearer",
            "GitHub Action",
            "FAQ",
            "Gebruiksvoorwaarden",
            "robots.txt",
        ):
            self.assertIn(needle, readme)
        self.assertIn("$2.40", readme)
        self.assertIn("$0.003", readme)
        self.assertIn("$0.00005", readme)
        self.assertIn("price_dropped", readme)
        self.assertIn("Powered by", readme)
        research = (ROOT / "docs" / "listing-research.md").read_text(encoding="utf-8")
        for needle in (
            "# Listing research:",
            "## Search terms",
            "## Rivals",
            "## Applied",
            "## Feature baseline",
            "## AI search (GEO/AEO)",
            "## Rank after live",
        ):
            self.assertIn(needle, research)
        for rival in ("memo23/funda-scraper", "ivanvs/funda-scraper", "easyapi/funda-nl-scraper", "parsebird/funda-scraper"):
            self.assertIn(rival, research)
        launch = (ROOT / "docs" / "launch-plan.md").read_text(encoding="utf-8")
        for needle in ("# Launch week:", "## Day 1", "## Day 2-3", "## Day 4-7", "## Measure"):
            self.assertIn(needle, launch)
        llms = (ROOT / "llms.txt").read_text(encoding="utf-8")
        self.assertIn("Funda Property Watch", llms)
        self.assertIn(ACTOR_URL, llms)
        action = (ROOT / "action.yml").read_text(encoding="utf-8")
        for needle in ("using: composite", "apify_token", "github.action_path", "state_file", "digest_path", "cities", "listing_type"):
            self.assertIn(needle, action)
        self.assertIn("MIT License", (ROOT / "LICENSE").read_text(encoding="utf-8"))

    def test_no_prohibited_links_or_credentials(self):
        for path in ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or "tests" in path.parts:
                continue
            if "__pycache__" in path.parts:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for bad in PROHIBITED:
                self.assertNotIn(bad, text.lower(), f"prohibited text {bad!r} in {path.relative_to(ROOT)}")


if __name__ == "__main__":
    unittest.main()
