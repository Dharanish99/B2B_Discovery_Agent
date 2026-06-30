"""
JustDial Apify Actor Probe Script — Phase 13.

Development-only utility to validate the configured JustDial actor.

Usage:
    cd backend
    python scripts/probe_justdial_actor.py

What it does:
  1. Checks APIFY_TOKEN is set. If missing, exits cleanly.
  2. Reads APIFY_JUSTDIAL_ACTOR_ID from settings.
  3. Runs the actor with the validated category/city schema.
  4. Saves actual input to:  docs/source_samples/justdial_sample_input.json
  5. Saves raw output to:    docs/source_samples/justdial_sample_output.json
  6. Prints observed top-level keys from first item.
  7. Tests normalization on each item.

This script never runs automatically — it is a manual validation tool.
Never hardcode APIFY_TOKEN in this file.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

# ── Ensure backend package is importable ──────────────────────────────────────
BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

# ── Load .env ─────────────────────────────────────────────────────────────────
from dotenv import load_dotenv
load_dotenv(BACKEND_DIR / ".env")


def main() -> None:
    print("=" * 60)
    print("JustDial Apify Actor Probe — Phase 13")
    print("=" * 60)

    # ── Check token ───────────────────────────────────────────────────────────
    try:
        from config.settings import get_settings
        settings = get_settings()
        token = settings.APIFY_TOKEN
        actor_id = settings.APIFY_JUSTDIAL_ACTOR_ID or "tugelbay/justdial-leads-extractor"
    except Exception as exc:
        print(f"[ERROR] Failed to load settings: {exc}")
        sys.exit(1)

    if not token:
        print("\n[PROBE SKIPPED]")
        print("APIFY_TOKEN missing — set it in .env before running the probe.")
        print("This is expected if you don't have an Apify account yet.")
        sys.exit(0)

    print(f"\nActor ID:   {actor_id}")
    print(f"Token:      ***{token[-4:]} (last 4 chars only)")

    # ── Build probe input ─────────────────────────────────────────────────────
    probe_input = {
        "_note": "Probe input — maxItems=3 for schema validation only",
        "category": "Digital Marketing Agencies",
        "city": "Mumbai",
        "maxItems": 3,
        "includeDetails": False,
        "proxyConfiguration": {
            "useApifyProxy": True,
            "apifyProxyGroups": ["RESIDENTIAL"],
            "apifyProxyCountry": "IN",
        },
    }
    print(f"\nProbe input: {json.dumps({k: v for k, v in probe_input.items() if k != '_note'}, indent=2)}")

    # ── Save probe input ──────────────────────────────────────────────────────
    docs_dir = BACKEND_DIR.parent / "docs" / "source_samples"
    docs_dir.mkdir(parents=True, exist_ok=True)

    input_path = docs_dir / "justdial_sample_input.json"
    with input_path.open("w", encoding="utf-8") as f:
        json.dump(probe_input, f, indent=2, ensure_ascii=False)
    print(f"\nSaved probe input → {input_path}")

    # ── Run actor ─────────────────────────────────────────────────────────────
    print(f"\nRunning actor '{actor_id}' (timeout=60s, maxItems=3)...")
    try:
        from services.discovery.providers.apify_provider import ApifyClientWrapper
        client = ApifyClientWrapper(token=token, timeout_seconds=60, max_retries=0)
        if not client.is_ready():
            print("[ERROR] apify-client not installed. Run: pip install apify-client")
            sys.exit(1)

        items = client.run_actor_and_get_items(
            actor_id=actor_id,
            actor_input=probe_input,
            limit=3,
        )
    except Exception as exc:
        print(f"\n[PROBE FAILED] Actor run error: {type(exc).__name__}: {exc}")
        print("\nPossible causes:")
        print("  - Invalid actor ID")
        print("  - Actor input schema rejected")
        print("  - Apify account/billing issue")
        print("  - Network/timeout error")
        print("\nUpdate docs/SOURCE_EVALUATION.md with the observed failure.")
        sys.exit(1)

    print(f"\nActor returned {len(items)} items.")

    if not items:
        print("\n[WARNING] Actor returned 0 items.")
        print("  - Check if the actor accepts this input schema")
        print("  - Try a different city or category")
        print("  - Check actor logs at https://console.apify.com/actors/runs")

        # Save empty output file
        output_path = docs_dir / "justdial_sample_output.json"
        with output_path.open("w", encoding="utf-8") as f:
            json.dump({
                "_note": "Actor returned 0 items during probe",
                "_actor_id": actor_id,
                "items": [],
            }, f, indent=2)
        print(f"Saved empty output → {output_path}")
        sys.exit(0)

    # ── Print observed keys ────────────────────────────────────────────────────
    print(f"\nObserved top-level keys in first item ({len(items[0])} keys):")
    for key in sorted(items[0].keys()):
        val = items[0][key]
        val_preview = str(val)[:60].replace("\n", " ")
        print(f"  {key!r:30s} → {val_preview!r}")

    # ── Save raw output ────────────────────────────────────────────────────────
    output_path = docs_dir / "justdial_sample_output.json"
    with output_path.open("w", encoding="utf-8") as f:
        json.dump({
            "_note": "Auto-generated by probe_justdial_actor.py — do not commit token",
            "_actor_id": actor_id,
            "_observed_keys": sorted(items[0].keys()) if items else [],
            "_sample_count": len(items),
            "items": items,
        }, f, indent=2, ensure_ascii=False)
    print(f"\nSaved raw output ({len(items)} items) → {output_path}")

    # ── Test normalization ────────────────────────────────────────────────────
    print("\nTesting normalization on probe items:")
    from services.discovery.adapters.justdial_actor_adapter import JustDialActorAdapter
    adapter = JustDialActorAdapter()
    normalized = adapter.normalize_items(items, search_id="probe-run")

    for i, lead in enumerate(normalized):
        print(f"\n  Item {i+1}: {lead.business_name!r}")
        print(f"    phone:    {lead.phone!r}")
        print(f"    website:  {lead.website!r}")
        print(f"    location: {lead.location!r}")
        print(f"    confidence: {lead.source_confidence}")

    rejected = len(items) - len(normalized)
    print(f"\nNormalized: {len(normalized)}/{len(items)} ({rejected} rejected)")

    print("\n" + "=" * 60)
    print("PROBE COMPLETE — Update docs/SOURCE_EVALUATION.md with results.")
    print("=" * 60)


if __name__ == "__main__":
    main()
