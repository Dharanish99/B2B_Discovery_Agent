"""
Probe Script: Startup India Source (Phase 17).

Checks Startup India configuration. Behavior depends on mode:

  validation_only: logs that this mode produces no leads (expected).
  dataset_file:    reads first 3 rows from configured file.
  api:             checks if endpoint is configured (skeleton).

Usage:
    python backend/scripts/probe_startup_india_source.py

Safe to run in any environment — reads local files only, no HTTP calls.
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
    print("Startup India Source Probe — Phase 17")
    print("=" * 60)

    startup_enabled  = getattr(settings, "STARTUP_SOURCES_ENABLED", False)
    si_enabled       = getattr(settings, "STARTUP_INDIA_ENABLED", False)
    mode             = getattr(settings, "STARTUP_INDIA_SOURCE_MODE", "validation_only")
    dataset_path     = getattr(settings, "STARTUP_INDIA_DATASET_PATH", "")
    api_base_url     = getattr(settings, "STARTUP_INDIA_API_BASE_URL", "")
    max_results      = getattr(settings, "STARTUP_INDIA_MAX_RESULTS", 50)

    print(f"\nConfig check:")
    print(f"  STARTUP_SOURCES_ENABLED          : {startup_enabled}")
    print(f"  STARTUP_INDIA_ENABLED            : {si_enabled}")
    print(f"  STARTUP_INDIA_SOURCE_MODE        : {mode}")
    print(f"  STARTUP_INDIA_DATASET_PATH       : {dataset_path or '(not set)'}")
    print(f"  STARTUP_INDIA_API_BASE_URL       : {api_base_url or '(not set)'}")
    print(f"  STARTUP_INDIA_MAX_RESULTS        : {max_results}")

    if not startup_enabled:
        print("\n[SKIP] STARTUP_SOURCES_ENABLED=false — probe skipped.")
        return

    if not si_enabled:
        print("\n[SKIP] STARTUP_INDIA_ENABLED=false — probe skipped.")
        return

    print(f"\n[MODE] {mode}")

    if mode == "validation_only":
        print(
            "\n[OK] validation_only mode is active.\n"
            "Startup India will provide sector/state CONTEXT only.\n"
            "0 leads generated — this is expected and correct behavior.\n\n"
            "To generate startup leads from Startup India data:\n"
            "  1. Download a company-level dataset (CSV/JSON) from the Startup India portal.\n"
            "  2. Set STARTUP_INDIA_DATASET_PATH=/absolute/path/to/file.csv\n"
            "  3. Set STARTUP_INDIA_SOURCE_MODE=dataset_file\n"
            "  4. Re-run this probe."
        )
        _write_sample_files(aggregate_only=True)
        return

    elif mode == "dataset_file":
        if not dataset_path:
            print(
                "\n[ERROR] STARTUP_INDIA_DATASET_PATH is not set.\n"
                "Provide the absolute path to a CSV or JSON dataset file."
            )
            return

        path = Path(dataset_path)
        if not path.exists():
            print(f"\n[ERROR] File not found: {dataset_path}")
            return

        print(f"\n[OK] Dataset file found: {path.name}")
        _probe_dataset_file(path)

    elif mode == "api":
        if not api_base_url:
            print(
                "\n[ERROR] STARTUP_INDIA_API_BASE_URL is not set.\n"
                "Official Startup India API endpoint required.\n"
                "Do NOT reverse-engineer private portal APIs.\n"
                "Use dataset_file mode instead."
            )
            return
        print(
            f"\n[CONFIGURED] API base URL: {api_base_url}\n"
            "[ACTION REQUIRED] API mode is a skeleton — implement endpoint call\n"
            "in startup_india_provider.py after confirming official API documentation."
        )

    print("\n[DONE] Startup India probe complete.")


def _probe_dataset_file(path: Path) -> None:
    """Read and display first 3 rows of the dataset file."""
    try:
        import csv

        suffix = path.suffix.lower()
        rows = []

        if suffix == ".json":
            with path.open("r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                rows = data[:3]
            elif isinstance(data, dict):
                for key in ("data", "results", "startups", "companies", "items"):
                    if isinstance(data.get(key), list):
                        rows = data[key][:3]
                        break
        elif suffix in (".csv", ".tsv"):
            with path.open("r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                rows = [dict(row) for row in list(reader)[:3]]
        else:
            print(f"[ERROR] Unsupported file format: {suffix}")
            return

        print(f"\n[SAMPLE] First {len(rows)} rows:")
        for i, row in enumerate(rows):
            print(f"\n  Row {i + 1}:")
            for k, v in list(row.items())[:10]:
                print(f"    {k}: {v}")

        print(f"\n[KEYS] Observed columns: {list(rows[0].keys()) if rows else '(empty)'}")

        # Check for company-level vs aggregate-only
        from services.discovery.adapters.startup_india_adapter import StartupIndiaAdapter
        adapter = StartupIndiaAdapter()
        if rows and all(adapter.is_aggregate_only(row) for row in rows):
            print(
                "\n[WARNING] First 3 rows appear to be AGGREGATE-ONLY data.\n"
                "No leads will be created from this dataset.\n"
                "Aggregate data (state/sector totals) is stored as metadata context only."
            )
        else:
            print("\n[OK] Dataset contains company-level rows. Leads will be created.")

        # Write sample files
        base = Path(__file__).resolve().parents[2] / "docs" / "source_samples"
        base.mkdir(parents=True, exist_ok=True)

        with (base / "startup_india_sample_input.json").open("w", encoding="utf-8") as f:
            json.dump(
                {"_note": "Startup India probe sample input", "file": str(path.name)},
                f, indent=2, ensure_ascii=False,
            )

        with (base / "startup_india_sample_output.json").open("w", encoding="utf-8") as f:
            json.dump(
                {
                    "_note": "Startup India probe sample output",
                    "_file": str(path.name),
                    "_observed_keys": list(rows[0].keys()) if rows else [],
                    "items": rows,
                },
                f, indent=2, ensure_ascii=False,
            )

        print(f"\n[SAVED] Sample files written to {base}")

    except Exception as exc:
        print(f"[ERROR] Could not read dataset: {exc}")


def _write_sample_files(aggregate_only: bool = False) -> None:
    """Write placeholder sample files."""
    base = Path(__file__).resolve().parents[2] / "docs" / "source_samples"
    base.mkdir(parents=True, exist_ok=True)

    with (base / "startup_india_sample_input.json").open("w", encoding="utf-8") as f:
        json.dump(
            {
                "_note": "Startup India probe — validation_only mode, no live call",
                "_mode": "validation_only",
            },
            f, indent=2, ensure_ascii=False,
        )

    with (base / "startup_india_sample_output.json").open("w", encoding="utf-8") as f:
        json.dump(
            {
                "_note": "Startup India probe — placeholder schema for dataset_file mode",
                "_status": "validation_only mode active — 0 leads generated",
                "_expected_company_level_fields": [
                    "startup_name/company_name/name",
                    "sector/focusSector",
                    "city/state",
                    "website",
                    "dpiitRecognized/recognitionNumber",
                    "cin/CIN",
                    "founded_year/incorporationDate",
                ],
                "_expected_aggregate_fields_that_do_not_create_leads": [
                    "total_startups/totalStartups",
                    "count",
                    "stateTotal",
                    "sectorCount",
                ],
                "items": [],
            },
            f, indent=2, ensure_ascii=False,
        )


if __name__ == "__main__":
    main()
