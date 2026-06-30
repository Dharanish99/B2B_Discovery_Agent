"""
Probe Script: Apify Tracxn Actor (Phase 17, Experimental).

Checks Apify Tracxn configuration and optionally runs the actor with maxItems=3.

Usage:
    python backend/scripts/probe_apify_tracxn_actor.py

Requires APIFY_TRACXN_ENABLED=true and APIFY_TOKEN to make a live run.
Exits cleanly if disabled.
"""

import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)


def main() -> None:
    try:
        from config.settings import get_settings
        settings = get_settings()
    except Exception as exc:
        logger.error("Could not load settings: %s", exc)
        sys.exit(1)

    print("\n" + "=" * 60)
    print("Apify Tracxn Actor Probe — Phase 17 (EXPERIMENTAL)")
    print("=" * 60)

    startup_enabled      = getattr(settings, "STARTUP_SOURCES_ENABLED", False)
    apify_enabled        = getattr(settings, "APIFY_ENABLED", False)
    apify_tracxn_enabled = getattr(settings, "APIFY_TRACXN_ENABLED", False)
    apify_token          = getattr(settings, "APIFY_TOKEN", "")
    actor_id             = getattr(settings, "APIFY_TRACXN_ACTOR_ID", "fresh_cliff/tracxn-scraper-api")
    max_items            = getattr(settings, "APIFY_TRACXN_MAX_ITEMS", 25)
    timeout              = getattr(settings, "APIFY_TRACXN_TIMEOUT_SECONDS", 180)

    print(f"\nConfig check:")
    print(f"  STARTUP_SOURCES_ENABLED    : {startup_enabled}")
    print(f"  APIFY_ENABLED              : {apify_enabled}")
    print(f"  APIFY_TRACXN_ENABLED       : {apify_tracxn_enabled}")
    print(f"  APIFY_TOKEN                : {'SET (***hidden***)' if apify_token else 'NOT SET'}")
    print(f"  APIFY_TRACXN_ACTOR_ID      : {actor_id}")
    print(f"  APIFY_TRACXN_MAX_ITEMS     : {max_items}")
    print(f"  APIFY_TRACXN_TIMEOUT_SECONDS: {timeout}")

    if not startup_enabled:
        print("\n[SKIP] STARTUP_SOURCES_ENABLED=false — probe skipped.")
        return

    if not apify_enabled:
        print("\n[SKIP] APIFY_ENABLED=false — probe skipped.")
        return

    if not apify_tracxn_enabled:
        print("\n[SKIP] APIFY_TRACXN_ENABLED=false — probe skipped.")
        print("This actor is EXPERIMENTAL. Enable only after verifying actor schema.")
        return

    if not apify_token:
        print("\n[SKIP] APIFY_TOKEN is missing.")
        return

    print(f"\n[EXPERIMENTAL WARNING]")
    print(f"  Actor: {actor_id}")
    print(f"  This is an unofficial Tracxn scraper. Schema may change without notice.")
    print(f"  Prefer official Tracxn API access when available.")

    print(f"\n[RUNNING] Probe run with maxItems=3...")

    try:
        from services.discovery.providers.apify_provider import ApifyClientWrapper
        client = ApifyClientWrapper(token=apify_token, timeout_seconds=timeout, max_retries=1)

        if not client.is_ready():
            print("[ERROR] apify-client not installed. Run: pip install apify-client")
            return

        actor_input = {
            "searchQueries": ["AI startups in Bengaluru"],
            "location": "Bengaluru",
            "maxItems": 3,
        }

        raw_items = client.run_actor_and_get_items(
            actor_id=actor_id,
            actor_input=actor_input,
            limit=3,
        )

        print(f"\n[OK] Actor returned {len(raw_items)} items")

        if raw_items:
            print(f"[KEYS] Observed keys in first item: {list(raw_items[0].keys())}")
            print("\n[SAMPLE] First item (truncated):")
            sample = {k: v for k, v in list(raw_items[0].items())[:15]}
            print(json.dumps(sample, indent=2, ensure_ascii=False, default=str))

        # Save sample files
        base = Path(__file__).resolve().parents[2] / "docs" / "source_samples"
        base.mkdir(parents=True, exist_ok=True)

        with (base / "apify_tracxn_sample_input.json").open("w", encoding="utf-8") as f:
            json.dump(
                {"_note": "EXPERIMENTAL — auto-saved by probe", **actor_input},
                f, indent=2, ensure_ascii=False,
            )

        with (base / "apify_tracxn_sample_output.json").open("w", encoding="utf-8") as f:
            json.dump(
                {
                    "_note": "EXPERIMENTAL — auto-saved by probe",
                    "_actor_id": actor_id,
                    "_sample_count": len(raw_items),
                    "_observed_keys": list(raw_items[0].keys()) if raw_items else [],
                    "items": raw_items[:3],
                },
                f, indent=2, ensure_ascii=False, default=str,
            )

        print(f"\n[SAVED] Sample files written to {base}")

    except Exception as exc:
        print(f"[ERROR] Actor run failed: {exc}")
        _write_placeholder_samples(actor_id)

    print("\n[DONE] Apify Tracxn probe complete.")


def _write_placeholder_samples(actor_id: str) -> None:
    """Write placeholder sample files when live run fails."""
    base = Path(__file__).resolve().parents[2] / "docs" / "source_samples"
    base.mkdir(parents=True, exist_ok=True)

    with (base / "apify_tracxn_sample_input.json").open("w", encoding="utf-8") as f:
        json.dump(
            {
                "_note": "EXPERIMENTAL placeholder — live run failed",
                "_actor_id": actor_id,
                "searchQueries": ["AI startups in Bengaluru"],
                "location": "Bengaluru",
                "maxItems": 3,
            },
            f, indent=2, ensure_ascii=False,
        )

    with (base / "apify_tracxn_sample_output.json").open("w", encoding="utf-8") as f:
        json.dump(
            {
                "_note": "EXPERIMENTAL placeholder — no live data available",
                "_actor_id": actor_id,
                "_status": "probe_failed_or_actor_unavailable",
                "_expected_fields": [
                    "name/companyName/startupName",
                    "sector/industry",
                    "city/headquarters",
                    "website/websiteUrl",
                    "tracxnUrl/profileUrl",
                    "stage/fundingStage",
                    "totalFunding",
                    "founders/founderNames",
                    "investors/investorNames",
                    "foundedYear",
                    "description",
                ],
                "items": [],
            },
            f, indent=2, ensure_ascii=False,
        )


if __name__ == "__main__":
    main()
