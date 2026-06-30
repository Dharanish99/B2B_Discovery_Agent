"""
Probe Script: Tracxn Source (Phase 17).

Checks Tracxn configuration and exits cleanly if credentials are missing.
If credentials are present, documents the API contract gap and what's needed.

Usage:
    python backend/scripts/probe_tracxn_source.py

Safe to run in any environment — never makes live API calls unless
all required config is present AND endpoint contract is confirmed.
"""

import os
import sys
import json
import logging
from pathlib import Path

# Allow running from project root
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
    print("Tracxn Source Probe — Phase 17")
    print("=" * 60)

    # Check flags
    startup_enabled = getattr(settings, "STARTUP_SOURCES_ENABLED", False)
    tracxn_enabled  = getattr(settings, "TRACXN_ENABLED", False)
    api_key         = getattr(settings, "TRACXN_API_KEY", "")
    api_base_url    = getattr(settings, "TRACXN_API_BASE_URL", "")
    mode            = getattr(settings, "TRACXN_SOURCE_MODE", "official_api")
    timeout         = getattr(settings, "TRACXN_API_TIMEOUT_SECONDS", 30)
    max_results     = getattr(settings, "TRACXN_MAX_RESULTS", 50)

    print(f"\nConfig check:")
    print(f"  STARTUP_SOURCES_ENABLED : {startup_enabled}")
    print(f"  TRACXN_ENABLED          : {tracxn_enabled}")
    print(f"  TRACXN_API_KEY          : {'SET (***hidden***)' if api_key else 'NOT SET'}")
    print(f"  TRACXN_API_BASE_URL     : {api_base_url or 'NOT SET'}")
    print(f"  TRACXN_SOURCE_MODE      : {mode}")
    print(f"  TRACXN_API_TIMEOUT_SECONDS : {timeout}")
    print(f"  TRACXN_MAX_RESULTS      : {max_results}")

    # Exit cleanly if not configured
    if not startup_enabled:
        print("\n[SKIP] STARTUP_SOURCES_ENABLED=false — Tracxn probe skipped.")
        print("Set STARTUP_SOURCES_ENABLED=true and TRACXN_ENABLED=true to enable.")
        return

    if not tracxn_enabled:
        print("\n[SKIP] TRACXN_ENABLED=false — Tracxn probe skipped.")
        return

    if not api_key:
        print("\n[SKIP] TRACXN_API_KEY is missing.")
        print("Obtain an API key from the official Tracxn platform.")
        return

    if not api_base_url:
        print("\n[SKIP] TRACXN_API_BASE_URL is missing.")
        print(
            "Official Tracxn API contract is required before live enablement.\n"
            "To enable:\n"
            "  1. Contact Tracxn for official API access.\n"
            "  2. Set TRACXN_API_BASE_URL to the confirmed endpoint (e.g., https://tracxn.com/api/v2).\n"
            "  3. Implement the API call in tracxn_provider.py (see the TODO block).\n"
            "  4. Verify the auth scheme (Bearer vs. X-API-Key vs. OAuth)."
        )
        return

    print(f"\n[CONFIGURED] API key and base URL are set.")
    print(
        "\n[ACTION REQUIRED]\n"
        "The TracxnProvider skeleton is implemented. To complete live integration:\n"
        "  1. Confirm the exact endpoint path (e.g., /companies/search, /startups/search).\n"
        "  2. Confirm the auth header format.\n"
        "  3. Confirm the request body schema.\n"
        "  4. Fill in the TODO block in:\n"
        "     backend/services/discovery/providers/tracxn_provider.py\n"
        "  5. Re-run this probe to test the live call.\n"
        "\nSample input that will be sent once implemented:"
    )
    sample_input = {
        "_note": "Tracxn probe sample input — NOT a live call",
        "queries": ["AI startups in Bengaluru", "SaaS startups in India"],
        "location": "Bengaluru",
        "limit": max_results,
    }
    print(json.dumps(sample_input, indent=2))

    # Write sample files
    base = Path(__file__).resolve().parents[2] / "docs" / "source_samples"
    base.mkdir(parents=True, exist_ok=True)

    with (base / "tracxn_sample_input.json").open("w", encoding="utf-8") as f:
        json.dump(
            {**sample_input, "_status": "probe_only_not_live"},
            f, indent=2, ensure_ascii=False,
        )

    sample_output = {
        "_note": "Tracxn probe sample output — NOT live data",
        "_status": "API contract not yet confirmed. This is a schema placeholder.",
        "_expected_fields": [
            "name/companyName/startupName",
            "sector/industry",
            "city/location/headquarters",
            "website/websiteUrl",
            "tracxnUrl/profileUrl",
            "stage/fundingStage",
            "totalFunding/fundingAmount",
            "founders/founderNames",
            "investors/investorNames",
            "foundedYear",
            "employeeRange/employees",
            "description/shortDescription",
        ],
        "items": [],
    }
    with (base / "tracxn_sample_output.json").open("w", encoding="utf-8") as f:
        json.dump(sample_output, f, indent=2, ensure_ascii=False)

    print(f"\n[SAVED] Sample files written to {base}")
    print("\n[DONE] Tracxn probe complete. Implement TODO block before enabling.")


if __name__ == "__main__":
    main()
