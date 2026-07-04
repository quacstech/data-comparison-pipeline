# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A pipeline that fetches the same entity from two upstream APIs (API1, API2) and will compare
their responses against a rules file. Currently only the fetch stage is implemented
(`scripts/00_fetch_responses.py`); the comparison stage implied by `config/comparison_config.yaml`
and the empty `results/` directory has not been written yet. Scripts are numbered (`00_...`) to
signal pipeline order — a future comparison script would be `01_...`.

There is no dependency manifest (no requirements.txt/pyproject.toml) — `00_fetch_responses.py`
is stdlib-only by design (`urllib`, `csv`, `json`, no third-party HTTP client).

## Running the fetch stage

```bash
# Live mode: calls API1_BASE_URL/{entity_id} and API2_BASE_URL/{entity_id} with Bearer auth
python3 scripts/00_fetch_responses.py

# Mock mode: copies fixtures from config/samples/ instead of hitting real APIs
python3 scripts/00_fetch_responses.py --mock
```

Live mode reads `API1_BASE_URL`, `API2_BASE_URL`, `API1_TOKEN`, `API2_TOKEN` from a `.env` file
at the repo root (parsed manually in `load_env()`, not committed to git — none exists yet).

## Data flow

1. `data/input/entities.csv` — single-column list of entity IDs (header `entity_id`) to process.
2. For each entity ID, `00_fetch_responses.py` fetches/copies both `API1_{entity_id}.json` and
   `API2_{entity_id}.json`.
3. If both calls succeed, both files land in `data/responses/`.
4. If either call fails, **both** files for that entity pair are moved to `data/error/`
   (`move_pair_to_error`) — pairs are always kept together so partial/mismatched pairs never sit
   in `data/responses/`. The failed side gets a synthetic error payload
   (`{error, entity_id, api, message, timestamp}`) instead of real API data.
5. `config/samples/API{1,2}_{entity_id}.json` are the fixtures `--mock` mode copies from. Not
   every entity in `entities.csv` has both a API1 and API2 sample — that's expected and is how
   the mock error path gets exercised (e.g. only `ENT-2023-00892541` has both samples; other
   entities in the CSV will error and land in `data/error/` under `--mock`).

## Comparison config (`config/comparison_config.yaml`)

Defines rules for the not-yet-built comparison stage, keyed by dot-path into the entity JSON
(e.g. `entity.personal.contact.email`):

- `exclusions` — fields to ignore entirely when diffing API1 vs API2.
- `value_maps` — pairs of values from API1/API2 that should be treated as equal even though the
  literal strings differ (e.g. `status: "active"` on one side equals `"enabled"` on the other).
- `custom_rules` — per-field validation independent of the A/B diff: `not_empty`, `not_null`, or
  `regex` (with a `pattern`).

When implementing the comparison stage, consume this file rather than hardcoding field-level
logic — it's the intended single source of truth for what counts as a match.

## Entity JSON shape

Both APIs return the same nested shape (see `config/samples/*.json` for full examples):
`entity.{id, reference_number, created_at, status, personal, financial, insurance}`, where
`personal` nests `contact.address`, `family.dependants[]`, `employment`; `financial` nests
`accounts[]`, `loans[]`; `insurance` nests `policies[].claims[]`. Real-world discrepancies between
API1 and API2 for the same entity are expected on fields like `status` or
`personal.family.marital_status` — that's exactly what `value_maps` exists to normalize.
