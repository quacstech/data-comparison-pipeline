#!/usr/bin/env python3
"""
00_fetch_responses.py

Reads entity IDs from data/input/entities.csv, calls API1 and API2 for each,
saves responses to data/responses/ as API1_{{entity_id}}.json and API2_{{entity_id}}.json.

If either call fails or returns an error, both files are moved to data/error/.

Usage:
    python scripts/00_fetch_responses.py           # live API calls
    python scripts/00_fetch_responses.py --mock    # copies from config/samples/
"""

import os
import csv
import json
import shutil
import argparse
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

# ── Paths ──────────────────────────────────────────────────────────────────────
BASE_DIR      = Path(__file__).resolve().parent.parent
INPUT_CSV     = BASE_DIR / "data" / "input" / "entities.csv"
RESPONSES_DIR = BASE_DIR / "data" / "responses"
ERROR_DIR     = BASE_DIR / "data" / "error"
SAMPLES_DIR   = BASE_DIR / "config" / "samples"


def ensure_dirs():
    RESPONSES_DIR.mkdir(parents=True, exist_ok=True)
    ERROR_DIR.mkdir(parents=True, exist_ok=True)


def load_env():
    """Load .env file manually — no external dependencies."""
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return
    with open(env_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


def read_entity_ids(csv_path: Path) -> list:
    ids = []
    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        for row in reader:
            if row and row[0].strip() and row[0].strip().lower() != "entity_id":
                ids.append(row[0].strip())
    return ids


def fetch_json(url: str, token: str) -> tuple:
    """
    Fetch JSON from url using Bearer token.
    Returns (data, error_message). error_message is None on success.
    """
    request = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read().decode("utf-8")
            data = json.loads(raw)
            return data, None
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8") if e.fp else ""
        return {}, f"HTTP {e.code}: {e.reason} — {body}"
    except urllib.error.URLError as e:
        return {}, f"URL error: {e.reason}"
    except json.JSONDecodeError as e:
        return {}, f"JSON decode error: {e}"
    except Exception as e:
        return {}, f"Unexpected error: {e}"


def copy_mock(entity_id: str, api: str) -> tuple:
    """
    In mock mode, copy API1_{{entity_id}}.json or API2_{{entity_id}}.json
    from config/samples/ to data/responses/.
    """
    src = SAMPLES_DIR / f"{api}_{entity_id}.json"
    dst = RESPONSES_DIR / f"{api}_{entity_id}.json"

    if not src.exists():
        return {}, f"Sample file not found: {src}"

    try:
        shutil.copy2(str(src), str(dst))
        with open(dst, encoding="utf-8") as f:
            return json.load(f), None
    except json.JSONDecodeError as e:
        return {}, f"JSON decode error in sample file: {e}"
    except Exception as e:
        return {}, f"Copy error: {e}"


def save_json(path: Path, data: dict):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def error_payload(entity_id: str, api: str, message: str) -> dict:
    return {
        "error": True,
        "entity_id": entity_id,
        "api": api,
        "message": message,
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    }


def move_pair_to_error(entity_id: str, reason: str):
    """Move both files of a pair to data/error/ regardless of which one failed."""
    for api in ("API1", "API2"):
        src = RESPONSES_DIR / f"{api}_{entity_id}.json"
        dst = ERROR_DIR / f"{api}_{entity_id}.json"
        if src.exists():
            shutil.move(str(src), str(dst))
            print(f"  → moved {src.name} to error/")
    print(f"  ✗ pair {entity_id} moved to error — {reason}")


def process_entity_live(entity_id: str):
    api1_base  = os.getenv("API1_BASE_URL", "")
    api2_base  = os.getenv("API2_BASE_URL", "")
    api1_token = os.getenv("API1_TOKEN", "")
    api2_token = os.getenv("API2_TOKEN", "")

    api1_path = RESPONSES_DIR / f"API1_{entity_id}.json"
    api2_path = RESPONSES_DIR / f"API2_{entity_id}.json"

    data1, err1 = fetch_json(f"{api1_base}/{entity_id}", api1_token)
    if err1:
        save_json(api1_path, error_payload(entity_id, "API1", err1))
    else:
        save_json(api1_path, data1)
        print(f"  ✓ API1 saved")

    data2, err2 = fetch_json(f"{api2_base}/{entity_id}", api2_token)
    if err2:
        save_json(api2_path, error_payload(entity_id, "API2", err2))
    else:
        save_json(api2_path, data2)
        print(f"  ✓ API2 saved")

    if err1 or err2:
        move_pair_to_error(entity_id, err1 or err2)


def process_entity_mock(entity_id: str):
    api1_path = RESPONSES_DIR / f"API1_{entity_id}.json"
    api2_path = RESPONSES_DIR / f"API2_{entity_id}.json"

    _, err1 = copy_mock(entity_id, "API1")
    if err1:
        save_json(api1_path, error_payload(entity_id, "API1", err1))
    else:
        print(f"  ✓ API1 copied from samples")

    _, err2 = copy_mock(entity_id, "API2")
    if err2:
        save_json(api2_path, error_payload(entity_id, "API2", err2))
    else:
        print(f"  ✓ API2 copied from samples")

    if err1 or err2:
        move_pair_to_error(entity_id, err1 or err2)


def main():
    parser = argparse.ArgumentParser(description="Fetch API responses for all entities.")
    parser.add_argument("--mock", action="store_true", help="Copy from config/samples/ instead of live API calls.")
    args = parser.parse_args()

    load_env()
    ensure_dirs()

    if not INPUT_CSV.exists():
        print(f"ERROR: input CSV not found at {INPUT_CSV}")
        return

    entity_ids = read_entity_ids(INPUT_CSV)
    if not entity_ids:
        print("ERROR: no entity IDs found in CSV.")
        return

    mode = "MOCK" if args.mock else "LIVE"
    print(f"── Fetch responses [{mode}] ──────────────────────────────")
    print(f"   entities : {len(entity_ids)}")
    print(f"   output   : {RESPONSES_DIR}")

    for entity_id in entity_ids:
        print(f"\n[{entity_id}]")
        if args.mock:
            process_entity_mock(entity_id)
        else:
            process_entity_live(entity_id)

    print(f"\n── Done ─────────────────────────────────────────────────")


if __name__ == "__main__":
    main()
