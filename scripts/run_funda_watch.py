#!/usr/bin/env python3
"""Run the Funda Scraper Apify Actor and save new, changed, price-dropped or removed listings.

Standard library only. Used by the GitHub Action and usable as a CLI.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import pathlib
import re
import sys
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timezone

DEFAULT_ENDPOINT = (
    "https://api.apify.com/v2/acts/"
    "benthepythondev~funda-scraper/run-sync-get-dataset-items"
)
ACTOR_URL = "https://apify.com/benthepythondev/funda-scraper"
DEFAULT_CITIES = "amsterdam"
DEFAULT_LISTING_TYPE = "koop"
DEFAULT_MAX_RESULTS = 25
DETAIL_ID_RE = re.compile(r"/detail/[^/]+/[^/]+/[^/]+/(\d+)/?")
SNAPSHOT_FIELDS = (
    "listing_id",
    "url",
    "address",
    "postcode",
    "city",
    "neighbourhood",
    "district",
    "municipality",
    "province",
    "object_type",
    "offering_type",
    "construction_type",
    "price_eur",
    "price_condition",
    "bedrooms",
    "rooms",
    "floor_area_m2",
    "plot_area_m2",
    "energy_label",
    "agent",
    "agent_association",
    "agent_url",
    "publish_date",
    "status",
    "photo",
    "photo_count",
    "query",
    "source",
    "scraped_at",
    "watch_key",
)
TRACKED_FIELDS = (
    "address",
    "postcode",
    "city",
    "neighbourhood",
    "object_type",
    "offering_type",
    "price_eur",
    "bedrooms",
    "rooms",
    "floor_area_m2",
    "energy_label",
    "agent",
    "status",
)
NUMERIC_FIELDS = ("price_eur", "bedrooms", "rooms", "floor_area_m2", "plot_area_m2", "photo_count")


def clean(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def place(value: object) -> str:
    folded = unicodedata.normalize("NFKD", clean(value).lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", folded).strip("-")


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise SystemExit(f"{name} must be an integer, got {raw!r}") from exc


def split_cities(value: object) -> list[str]:
    if isinstance(value, (list, tuple)):
        parts = [clean(item) for item in value]
    else:
        parts = [part.strip() for part in re.split(r"[,\n;]+", str(value or ""))]
    cities: list[str] = []
    seen: set[str] = set()
    for part in parts:
        if not part:
            continue
        if len(part) > 100:
            raise ValueError("each city entry must be 100 characters or fewer")
        key = place(part)
        if not key:
            raise ValueError(f"city entry {part!r} has no letters or digits")
        if key not in seen:
            seen.add(key)
            cities.append(part)
    if not cities:
        cities = [DEFAULT_CITIES]
    if len(cities) > 20:
        raise ValueError("cities accepts at most 20 places per run")
    return cities


def parse_int(value: object, *, label: str, low: int, high: int, default: int = 0) -> int:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        raise ValueError(f"{label} must be an integer between {low} and {high}")
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be an integer between {low} and {high}") from exc
    if not low <= number <= high:
        raise ValueError(f"{label} must be between {low} and {high}")
    return number


def build_input(
    *,
    cities: object = DEFAULT_CITIES,
    listing_type: object = DEFAULT_LISTING_TYPE,
    max_results: object = DEFAULT_MAX_RESULTS,
    min_price: object = 0,
    max_price: object = 0,
    min_bedrooms: object = 0,
) -> dict:
    places = split_cities(cities)
    listing_text = clean(listing_type).lower() or DEFAULT_LISTING_TYPE
    if listing_text in ("koop", "buy", "sale", "for-sale"):
        listing = "koop"
    elif listing_text in ("huur", "rent", "rental"):
        listing = "huur"
    else:
        raise ValueError("listing_type must be koop or huur")
    limit = parse_int(max_results, label="max_results", low=1, high=1000, default=DEFAULT_MAX_RESULTS)
    low_price = parse_int(min_price, label="min_price", low=0, high=100_000_000)
    high_price = parse_int(max_price, label="max_price", low=0, high=100_000_000)
    if low_price and high_price and low_price > high_price:
        raise ValueError("min_price must not be greater than max_price")
    bedrooms = parse_int(min_bedrooms, label="min_bedrooms", low=0, high=50)
    payload: dict = {"cities": places, "listingType": listing, "maxResults": limit}
    if low_price > 0:
        payload["minPrice"] = low_price
    if high_price > 0:
        payload["maxPrice"] = high_price
    if bedrooms > 0:
        payload["minBedrooms"] = bedrooms
    return payload


def split_filter(value: object, *, label: str, limit: int = 20, item_limit: int = 80) -> list[str]:
    if isinstance(value, (list, tuple)):
        parts = [clean(item) for item in value]
    else:
        parts = [part.strip() for part in str(value or "").split(",")]
    items: list[str] = []
    for part in parts:
        if not part:
            continue
        if len(part) > item_limit:
            raise ValueError(f"each {label} entry must be {item_limit} characters or fewer")
        if part.lower() not in [item.lower() for item in items]:
            items.append(part)
    if len(items) > limit:
        raise ValueError(f"{label} accepts at most {limit} entries per run")
    return items


def build_filters(*, keyword_filter: object = "", exclude_keyword: object = "") -> dict:
    keywords = split_filter(keyword_filter, label="keyword_filter")
    excludes = split_filter(exclude_keyword, label="exclude_keyword")
    return {
        "keyword_filter": ", ".join(keywords),
        "exclude_keyword": ", ".join(excludes),
    }


def watch_key(payload: dict, filters: dict) -> str:
    places = sorted({place(city) for city in payload.get("cities") or [DEFAULT_CITIES]})
    keywords = sorted({token.lower() for token in split_filter(filters.get("keyword_filter", ""), label="keyword_filter")})
    excludes = sorted({token.lower() for token in split_filter(filters.get("exclude_keyword", ""), label="exclude_keyword")})
    return (
        f"listing:{payload.get('listingType', DEFAULT_LISTING_TYPE)}"
        f"|cities:{','.join(places)}"
        f"|min:{payload.get('minPrice', 0)}"
        f"|max:{payload.get('maxPrice', 0)}"
        f"|beds:{payload.get('minBedrooms', 0)}"
        f"|kw:{','.join(keywords)}"
        f"|ex:{','.join(excludes)}"
    )


def extract_rows(response: object) -> list[object]:
    rows: object = response
    if isinstance(response, dict) and isinstance(response.get("data"), list):
        rows = response["data"]
    if isinstance(response, dict) and isinstance(response.get("items"), list):
        rows = response["items"]
    if isinstance(rows, dict):
        rows = [rows]
    return list(rows) if isinstance(rows, list) else []


def valid_rows(response: object) -> list[dict]:
    out: list[dict] = []
    for row in extract_rows(response):
        if not isinstance(row, dict) or row.get("status") == "no_results":
            continue
        if clean(row.get("url")):
            out.append(row)
    return out


def num(value: object) -> int | float | None:
    if value is None or isinstance(value, bool):
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return int(number) if number.is_integer() else number


def listing_id_of(row: dict, canonical_url: str) -> str:
    direct = clean(row.get("id"))
    if direct:
        return direct
    match = DETAIL_ID_RE.search(canonical_url)
    if match:
        return match.group(1)
    slug = re.sub(r"[^A-Za-z0-9]+", "-", re.sub(r"^https?://", "", canonical_url)).strip("-")[:120]
    return slug or clean(row.get("url"))


def canonical_url(raw_url: object) -> str:
    text = clean(raw_url)
    if not text:
        return ""
    text = re.sub(r"#.*$", "", text)
    text = re.sub(r"\?.*$", "", text)
    return text.rstrip("/") + "/"


def normalize_listing(row: dict, key: str, scraped_at: str = "") -> dict:
    url = canonical_url(row.get("url"))
    bedrooms = num(row.get("bedrooms"))
    rooms = num(row.get("rooms"))
    return {
        "listing_id": listing_id_of(row, url),
        "url": url,
        "address": clean(row.get("address")),
        "postcode": clean(row.get("postcode")).upper(),
        "city": clean(row.get("city")),
        "neighbourhood": clean(row.get("neighbourhood")),
        "district": clean(row.get("district")),
        "municipality": clean(row.get("municipality")),
        "province": clean(row.get("province")),
        "object_type": clean(row.get("object_type")),
        "offering_type": clean(row.get("offering_type")),
        "construction_type": clean(row.get("construction_type")),
        "price_eur": num(row.get("price")),
        "price_condition": clean(row.get("price_condition")),
        "bedrooms": int(bedrooms) if isinstance(bedrooms, (int, float)) else None,
        "rooms": int(rooms) if isinstance(rooms, (int, float)) else None,
        "floor_area_m2": num(row.get("floor_area_m2")),
        "plot_area_m2": num(row.get("plot_area_m2")),
        "energy_label": clean(row.get("energy_label")),
        "agent": clean(row.get("agent")),
        "agent_association": clean(row.get("agent_association")),
        "agent_url": clean(row.get("agent_url")),
        "publish_date": clean(row.get("publish_date")),
        "status": clean(row.get("status")),
        "photo": clean(row.get("photo")),
        "photo_count": int(num(row.get("photo_count")) or 0),
        "query": clean(row.get("query")),
        "source": "funda",
        "scraped_at": scraped_at,
        "watch_key": key,
    }


def parse_listings(response: object, key: str, scraped_at: str = "") -> list[dict]:
    listings: list[dict] = []
    seen: set[str] = set()
    for row in valid_rows(response):
        listing = normalize_listing(row, key, scraped_at)
        if not listing["listing_id"] or listing["listing_id"] in seen:
            continue
        seen.add(listing["listing_id"])
        listings.append(listing)
    listings.sort(key=lambda row: (row["city"].lower(), row["address"].lower(), row["listing_id"]))
    return listings


def matches_filters(listing: dict, filters: dict) -> bool:
    keywords = [token.lower() for token in split_filter(filters.get("keyword_filter", ""), label="keyword_filter")]
    excludes = [token.lower() for token in split_filter(filters.get("exclude_keyword", ""), label="exclude_keyword")]
    haystack = " ".join(
        clean(listing.get(field))
        for field in (
            "address", "city", "neighbourhood", "district", "municipality", "province",
            "postcode", "object_type", "offering_type", "construction_type", "energy_label",
            "agent", "status",
        )
    ).lower()
    if keywords and not any(token in haystack for token in keywords):
        return False
    if excludes and any(token in haystack for token in excludes):
        return False
    return True


def load_state(path: object) -> dict:
    text = clean(path)
    if not text:
        return {"scopes": {}}
    state_path = pathlib.Path(text)
    if not state_path.is_file():
        return {"scopes": {}}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {"scopes": {}}
    scopes = data.get("scopes") if isinstance(data, dict) else None
    return {"scopes": copy.deepcopy(scopes)} if isinstance(scopes, dict) else {"scopes": {}}


def save_state(path: object, state: dict) -> None:
    text = clean(path)
    if not text:
        return
    state_path = pathlib.Path(text)
    if state_path.parent and not state_path.parent.exists():
        state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = state_path.with_name(state_path.name + ".tmp")
    tmp_path.write_text(json.dumps(state, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp_path, state_path)


def field_value(field: str, row: dict) -> str:
    value = row.get(field)
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        number = float(value)
        return str(int(number)) if number.is_integer() else str(number)
    return clean(value)


def snapshot_of(row: dict, key: str = "") -> dict:
    snap: dict = {}
    for field in SNAPSHOT_FIELDS:
        if field in ("watch_key", "first_seen", "last_seen"):
            continue
        value = row.get(field)
        if field in NUMERIC_FIELDS:
            snap[field] = num(value)
        elif field == "photo_count":
            snap[field] = int(num(value) or 0)
        else:
            snap[field] = clean(value)
    snap["watch_key"] = clean(key) or clean(row.get("watch_key"))
    snap["first_seen"] = clean(row.get("first_seen")) or clean(row.get("scraped_at"))
    snap["last_seen"] = clean(row.get("last_seen")) or clean(row.get("scraped_at"))
    return snap


def sort_changes(changes: list[dict]) -> list[dict]:
    order = {"new": 0, "price_dropped": 1, "price_increased": 2, "updated": 3, "removed": 4}
    return sorted(
        changes,
        key=lambda change: (
            order.get(change.get("change_type", ""), 9),
            clean(change.get("city")).lower(),
            clean(change.get("address")).lower(),
            clean(change.get("listing_id")),
        ),
    )


def is_complete(
    rows: list[dict],
    *,
    places: list[str],
    max_results: int,
) -> bool:
    if not rows:
        return False
    normalized_places = {place(city) for city in (places or [DEFAULT_CITIES])}
    counts: dict[str, int] = {}
    for row in rows:
        city_key = place(row.get("query")) or place(row.get("city"))
        if city_key:
            counts[city_key] = counts.get(city_key, 0) + 1
    if any(counts.get(city_key, 0) >= max_results for city_key in normalized_places):
        return False
    if len(rows) >= max_results * max(1, len(normalized_places)):
        return False
    return True


def detect_changes(
    candidates: list[dict],
    state: object,
    *,
    watch: str,
    raw_count: int,
    raw_ids: set[str],
    complete: bool,
) -> tuple[list[dict], dict]:
    scopes = dict(state.get("scopes") or {}) if isinstance(state, dict) else {}
    previous = dict(scopes.get(watch) or {}) if isinstance(scopes.get(watch), dict) else {}
    next_scope = dict(previous)
    changes: list[dict] = []
    candidate_ids: set[str] = set()
    for row in candidates:
        listing_id = row["listing_id"]
        candidate_ids.add(listing_id)
        scraped = clean(row.get("scraped_at"))
        prev = previous.get(listing_id)
        if not isinstance(prev, dict):
            change = dict(row)
            change.update({
                "change_type": "new",
                "changed_fields": "",
                "previous": {},
                "previous_price_eur": None,
                "price_change_eur": None,
                "first_seen": scraped,
                "last_seen": scraped,
                "watch_key": watch,
            })
            changes.append(change)
            next_scope[listing_id] = snapshot_of({**row, "first_seen": scraped, "last_seen": scraped}, watch)
            continue
        changed: list[str] = []
        previous_values: dict = {}
        for field in TRACKED_FIELDS:
            before = field_value(field, prev)
            after = field_value(field, row)
            if before != after:
                changed.append(field)
                previous_values[field] = prev.get(field) if field in prev else ""
        first_seen = clean(prev.get("first_seen")) or scraped
        if not changed:
            snap = snapshot_of(prev, watch)
            snap["first_seen"] = first_seen
            snap["last_seen"] = scraped
            next_scope[listing_id] = snap
            continue
        change_type = "updated"
        previous_price = num(prev.get("price_eur"))
        current_price = num(row.get("price_eur"))
        if "price_eur" in changed and previous_price is not None and current_price is not None:
            if current_price < previous_price:
                change_type = "price_dropped"
            elif current_price > previous_price:
                change_type = "price_increased"
        price_change = (
            current_price - previous_price
            if "price_eur" in changed and previous_price is not None and current_price is not None
            else None
        )
        change = dict(row)
        change.update({
            "change_type": change_type,
            "changed_fields": ", ".join(changed),
            "previous": previous_values,
            "previous_price_eur": previous_price if price_change is not None else None,
            "price_change_eur": price_change,
            "first_seen": first_seen,
            "last_seen": scraped,
            "watch_key": watch,
        })
        changes.append(change)
        snap = snapshot_of(row, watch)
        snap["first_seen"] = first_seen
        snap["last_seen"] = scraped
        next_scope[listing_id] = snap

    if raw_count > 0 and complete:
        for listing_id in list(previous.keys()):
            if listing_id in candidate_ids or listing_id in raw_ids:
                continue
            prev = previous[listing_id]
            if not isinstance(prev, dict):
                continue
            snap = snapshot_of(prev, watch)
            change = {field: snap.get(field, "") for field in SNAPSHOT_FIELDS}
            change.update({
                "change_type": "removed",
                "changed_fields": "",
                "previous": snap,
                "previous_price_eur": None,
                "price_change_eur": None,
                "first_seen": clean(prev.get("first_seen")),
                "last_seen": clean(prev.get("last_seen")),
                "watch_key": watch,
            })
            changes.append(change)
            next_scope.pop(listing_id, None)

    next_state = {"scopes": {**scopes, watch: next_scope}}
    return sort_changes(changes), next_state


def change_counts(changes: list[dict]) -> dict[str, int]:
    counts = {"new": 0, "price_dropped": 0, "price_increased": 0, "updated": 0, "removed": 0}
    for change in changes:
        kind = change.get("change_type")
        if kind in counts:
            counts[kind] += 1
    return counts


def count_label(kind: str, count: int) -> str:
    if kind == "price_dropped":
        return f"{count} price drop" if count == 1 else f"{count} price drops"
    if kind == "price_increased":
        return f"{count} price increase" if count == 1 else f"{count} price increases"
    return f"{count} {kind}"


def format_subject(changes: list[dict]) -> str:
    if not changes:
        return "Funda listings: 0 changes"
    counts = change_counts(changes)
    parts = [
        count_label(label, counts[label])
        for label in ("new", "price_dropped", "price_increased", "updated", "removed")
        if counts[label]
    ]
    return f"Funda listing update: {', '.join(parts)}"


def format_eur(value: object) -> str:
    number = num(value)
    if number is None:
        return ""
    return "€ " + f"{int(round(number)):,}"


def format_digest(changes: list[dict]) -> str:
    if not changes:
        return "Funda listings: 0 changes"
    subject = format_subject(changes)
    lines: list[str] = []
    for index, change in enumerate(changes, start=1):
        status = clean(change.get("change_type")) or "change"
        changed = [part.strip() for part in clean(change.get("changed_fields")).split(",") if part.strip()]
        previous = change.get("previous") if isinstance(change.get("previous"), dict) else {}
        extras = [field for field in changed if field != "price_eur"]
        if status == "updated" and changed:
            status = "updated: " + ", ".join(
                f"{field} {clean(previous.get(field)) or '(empty)'} -> {field_value(field, change) or '(empty)'}"
                for field in changed
            )
        elif extras:
            status = f"{status}: " + ", ".join(
                f"{field} {clean(previous.get(field)) or '(empty)'} -> {field_value(field, change) or '(empty)'}"
                for field in extras
            )
        place_text = ", ".join(part for part in (clean(change.get("address")) or f"Listing {clean(change.get('listing_id'))}", clean(change.get("city"))) if part)
        previous_price = num(change.get("previous_price_eur"))
        current_price = num(change.get("price_eur"))
        if status.split(":")[0] in ("price_dropped", "price_increased") and previous_price is not None and current_price is not None:
            delta = current_price - previous_price
            price_text = f"price: {format_eur(previous_price)} -> {format_eur(current_price)} ({'-' if delta < 0 else '+'}{format_eur(abs(delta))})"
        elif current_price is not None:
            condition = clean(change.get("price_condition"))
            price_text = f"asking {format_eur(current_price)}" + (f" {condition}" if condition else "")
        else:
            price_text = "price not listed"
        meta = [price_text]
        if change.get("bedrooms") not in (None, ""):
            meta.append(f"{int(num(change.get('bedrooms')) or 0)} bed")
        if change.get("floor_area_m2") not in (None, ""):
            meta.append(f"{num(change.get('floor_area_m2'))} m²")
            if current_price is not None and num(change.get("floor_area_m2")):
                per_m2 = round(current_price / num(change.get("floor_area_m2")))
                meta.append(f"{format_eur(per_m2)}/m²")
        if clean(change.get("energy_label")):
            meta.append(f"energy {clean(change.get('energy_label'))}")
        if clean(change.get("object_type")):
            meta.append(clean(change.get("object_type")))
        if clean(change.get("offering_type")):
            meta.append(clean(change.get("offering_type")))
        if clean(change.get("postcode")):
            meta.append(clean(change.get("postcode")))
        block = [f"{index}. {place_text} ({status})", " | ".join(meta)]
        agent = clean(change.get("agent"))
        if agent:
            association = clean(change.get("agent_association"))
            agent_url = clean(change.get("agent_url"))
            agent_line = f"Agent: {agent}" + (f" ({association})" if association else "") + (f" {agent_url}" if agent_url else "")
            block.append(agent_line)
        if clean(change.get("url")):
            block.append(f"Listing: {clean(change.get('url'))}")
        lines.append("\n".join(block))
    return f"{subject}\n\n" + "\n\n".join(lines) + f"\n\nPowered by {ACTOR_URL}"


def request_listings(endpoint: str, payload: dict, token: str, *, probe: bool = False, timeout: int = 300) -> object:
    url = f"{endpoint}?timeout={timeout}&format=json&clean=true"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "User-Agent": "funda-scraper-n8n-workflow/1.0",
    }
    if probe:
        headers["X-IE-Probe"] = "1"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout + 30) as response:
            body = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"Apify Actor request failed with HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Apify Actor request failed: {exc.reason}") from exc
    try:
        return json.loads(body) if body.strip() else []
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Apify Actor returned non-JSON output: {body[:200]}") from exc


def write_github_output(path: str, outputs: dict[str, str]) -> None:
    with open(path, "a", encoding="utf-8") as handle:
        for key, value in outputs.items():
            if "\n" in value:
                handle.write(f"{key}<<FUNDA_EOF\n{value}\nFUNDA_EOF\n")
            else:
                handle.write(f"{key}={value}\n")


def write_text(path: object, text: str) -> str:
    target = clean(path)
    if not target:
        return ""
    output_path = pathlib.Path(target)
    if output_path.parent and not output_path.parent.exists():
        output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(text, encoding="utf-8")
    return str(output_path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Funda Scraper Actor and save changed Dutch property listings.")
    parser.add_argument("--token", default=os.environ.get("APIFY_TOKEN") or os.environ.get("FUNDA_APIFY_TOKEN"))
    parser.add_argument("--cities", default=os.environ.get("FUNDA_CITIES", DEFAULT_CITIES))
    parser.add_argument("--listing-type", default=os.environ.get("FUNDA_LISTING_TYPE", DEFAULT_LISTING_TYPE))
    parser.add_argument("--max-results", type=int, default=env_int("FUNDA_MAX_RESULTS", DEFAULT_MAX_RESULTS))
    parser.add_argument("--min-price", type=int, default=env_int("FUNDA_MIN_PRICE", 0))
    parser.add_argument("--max-price", type=int, default=env_int("FUNDA_MAX_PRICE", 0))
    parser.add_argument("--min-bedrooms", type=int, default=env_int("FUNDA_MIN_BEDROOMS", 0))
    parser.add_argument("--keyword-filter", default=os.environ.get("FUNDA_KEYWORD_FILTER", ""))
    parser.add_argument("--exclude-keyword", default=os.environ.get("FUNDA_EXCLUDE_KEYWORD", ""))
    parser.add_argument("--state-file", default=os.environ.get("FUNDA_STATE_FILE", "funda-listings-state.json"))
    parser.add_argument("--output", default=os.environ.get("FUNDA_OUTPUT_PATH", "funda-listings.json"))
    parser.add_argument("--digest-output", default=os.environ.get("FUNDA_DIGEST_PATH", "funda-listings-digest.txt"))
    parser.add_argument("--github-output", default="")
    parser.add_argument("--endpoint", default=os.environ.get("FUNDA_ENDPOINT", DEFAULT_ENDPOINT))
    parser.add_argument("--now", default=None, help="Override the scraped_at timestamp for tests (ISO 8601)")
    parser.add_argument("--probe", action="store_true", help="Add the X-IE-Probe header for live QA checks")
    parser.add_argument("--dry-run", action="store_true", help="Print the Actor input and filters without a request")
    args = parser.parse_args(argv)

    try:
        payload = build_input(
            cities=args.cities,
            listing_type=args.listing_type,
            max_results=args.max_results,
            min_price=args.min_price,
            max_price=args.max_price,
            min_bedrooms=args.min_bedrooms,
        )
        filters = build_filters(
            keyword_filter=args.keyword_filter,
            exclude_keyword=args.exclude_keyword,
        )
    except ValueError as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2

    key = watch_key(payload, filters)
    if args.dry_run:
        print(json.dumps(
            {
                "endpoint": args.endpoint,
                "input": payload,
                "watch_key": key,
                "state_file": args.state_file,
                "filters": filters,
            },
            indent=2,
        ))
        return 0

    if not args.token:
        print("Set APIFY_TOKEN or pass --token", file=sys.stderr)
        return 2

    scraped_at = args.now or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    try:
        response = request_listings(args.endpoint, payload, args.token, probe=args.probe)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    rows = valid_rows(response)
    all_listings = parse_listings(response, key, scraped_at)
    candidates = [row for row in all_listings if matches_filters(row, filters)]
    raw_ids = {row["listing_id"] for row in all_listings}
    complete = is_complete(
        rows,
        places=payload["cities"],
        max_results=payload["maxResults"],
    )
    if args.state_file:
        state = load_state(args.state_file)
        changes, next_state = detect_changes(
            candidates,
            state,
            watch=key,
            raw_count=len(rows),
            raw_ids=raw_ids,
            complete=complete,
        )
        save_state(args.state_file, next_state)
    else:
        changes = []
        for row in candidates:
            change = dict(row)
            change.update({
                "change_type": "new",
                "changed_fields": "",
                "previous": {},
                "previous_price_eur": None,
                "price_change_eur": None,
                "first_seen": scraped_at,
                "last_seen": scraped_at,
                "watch_key": key,
            })
            changes.append(change)
        changes = sort_changes(changes)

    digest = format_digest(changes)
    output_path = clean(args.output)
    if output_path:
        write_text(output_path, json.dumps(changes, indent=2, ensure_ascii=False) + "\n")
    digest_path = write_text(args.digest_output, digest + "\n")

    counts = change_counts(changes)
    print(digest)
    if output_path:
        print(f"\nSaved {len(changes)} changed listing rows to {output_path}")
    if args.github_output:
        write_github_output(
            args.github_output,
            {
                "count": str(len(changes)),
                "new_count": str(counts["new"]),
                "price_dropped_count": str(counts["price_dropped"]),
                "price_increased_count": str(counts["price_increased"]),
                "updated_count": str(counts["updated"]),
                "removed_count": str(counts["removed"]),
                "digest": digest,
                "output_path": output_path,
                "digest_path": digest_path,
                "watch_key": key,
            },
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
