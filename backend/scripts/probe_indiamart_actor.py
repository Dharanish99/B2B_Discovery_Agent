#!/usr/bin/env python3
"""
IndiaMART Actor Probe — Phase 26 (Diagnostic Variant Tester).

Replaces Phase 14 probe. Runs 5 input schema variants against the configured
actor to find which format produces results for CAD/manufacturing queries.

Usage:
    cd backend
    python scripts/probe_indiamart_actor.py [--variants A,B,C,D,E] [--limit 3]

Purpose:
  - Test 5 input schema variants (A-E) with manufacturing buyer queries
  - Save actual input/output to docs/source_samples/indiamart_probe_results.json
  - Print observed top-level keys from first successful item
  - Show which variant produces results
  - Run normalization to check adapter field mapping

Exits cleanly if APIFY_TOKEN missing. Never logs APIFY_TOKEN.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Optional

# ── Bootstrap Python path ──────────────────────────────────────────────────────
_BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_BACKEND_DIR))

try:
    from dotenv import load_dotenv
    load_dotenv(_BACKEND_DIR / ".env")
except ImportError:
    pass


# ── Probe business profile (CAD software selling to manufacturing buyers) ───────
_PROBE_PROFILE = {
    "business_name":    "DesignForge CAD Solutions",
    "business_type":    "CAD Software Company",
    "description":      "B2B CAD software for manufacturing design automation.",
    "services_offered": ["CAD software", "manufacturing design automation", "2D drafting"],
    "target_client_types": [
        "CNC machining companies",
        "mold manufacturers",
        "sheet metal fabricators",
        "precision engineering workshops",
        "automotive component manufacturers",
    ],
    "target_industries": [
        "CNC machining",
        "sheet metal fabrication",
        "mold manufacturing",
        "precision engineering",
        "industrial equipment manufacturing",
    ],
    "suggested_keywords": [
        "CAD software Coimbatore",
        "2D drafting software",
        "mold design software",
    ],
    "target_location": "Coimbatore",
}

# ── 5 Actor Input Variants ──────────────────────────────────────────────────────
# Each variant tests a different schema hypothesis. Only one may work.
def _build_variants(queries: list[str], location: str) -> list[dict]:
    return [
        # Variant A: Validated schema (queries list + category + location + maxResultsPerQuery)
        {
            "_variant": "A",
            "_description": "queries list + category + location (validated schema)",
            "queries": queries[:3],
            "category": "all",
            "location": location,
            "maxResultsPerQuery": 3,
        },
        # Variant B: searchQueries instead of queries
        {
            "_variant": "B",
            "_description": "searchQueries instead of queries",
            "searchQueries": queries[:3],
            "location": location,
            "maxResultsPerQuery": 3,
        },
        # Variant C: Single query string (query key)
        {
            "_variant": "C",
            "_description": "single query string with location embedded",
            "query": f"{queries[0]} {location}" if queries else f"manufacturers {location}",
            "maxItems": 3,
        },
        # Variant D: URL-based search
        {
            "_variant": "D",
            "_description": "IndiaMART search URL",
            "url": f"https://dir.indiamart.com/search.mp?ss={'+'.join(queries[0].split()[:2])}",
            "maxItems": 3,
        },
        # Variant E: query + city (separate field)
        {
            "_variant": "E",
            "_description": "query + city as separate fields (common alternate schema)",
            "query": queries[0] if queries else "manufacturers",
            "city": location,
            "maxItems": 3,
        },
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description="IndiaMART Actor Probe — Phase 26")
    parser.add_argument(
        "--variants", default="A,B,C,D,E",
        help="Comma-separated variants to test (A-E). Default: all."
    )
    parser.add_argument(
        "--limit", type=int, default=3,
        help="Max items to fetch per variant. Default: 3."
    )
    parser.add_argument(
        "--actor-id", default="",
        help="Override actor ID. Default: from settings/env."
    )
    args = parser.parse_args()

    selected_variants = set(v.strip().upper() for v in args.variants.split(","))

    print("=" * 65)
    print("IndiaMART Actor Probe — Phase 26 (Diagnostic Variant Tester)")
    print("=" * 65)

    # ── Check APIFY_TOKEN ─────────────────────────────────────────────────────
    token = os.environ.get("APIFY_TOKEN", "").strip()
    if not token:
        print("\n[SKIP] APIFY_TOKEN not set. Set it in .env to run a live probe.")
        return 0
    print(f"[OK] APIFY_TOKEN present ({len(token)} chars)")

    # ── Load settings ─────────────────────────────────────────────────────────
    try:
        from config.settings import get_settings
        settings = get_settings()
        actor_id   = args.actor_id or settings.APIFY_INDIAMART_ACTOR_ID
        input_mode = settings.APIFY_INDIAMART_INPUT_MODE
    except Exception as exc:
        print(f"[WARN] Settings load error: {exc}")
        actor_id   = args.actor_id or "thirdwatch/indiamart-supplier-scraper"
        input_mode = "validated_queries"

    print(f"[INFO] Actor ID:   {actor_id}")
    print(f"[INFO] Input mode: {input_mode}")

    # ── Build queries using Phase 26 adapter ──────────────────────────────────
    from services.discovery.adapters.indiamart_actor_adapter import IndiaMARTActorAdapter
    adapter = IndiaMARTActorAdapter()

    queries = adapter.build_indiamart_queries(_PROBE_PROFILE)
    location = _PROBE_PROFILE.get("target_location", "")
    print(f"\n[QUERIES] Generated {len(queries)} queries:")
    for i, q in enumerate(queries, 1):
        print(f"  {i}. {q}")

    # ── Build input variants ───────────────────────────────────────────────────
    all_variants = _build_variants(queries, location)
    variants_to_run = [v for v in all_variants if v["_variant"] in selected_variants]
    print(f"\n[VARIANTS] Testing {len(variants_to_run)} variant(s): {[v['_variant'] for v in variants_to_run]}")

    # ── Setup Apify client ────────────────────────────────────────────────────
    try:
        from apify_client import ApifyClient
    except ImportError:
        print("\n[ERROR] apify-client not installed. Run: pip install apify-client")
        return 1

    client = ApifyClient(token)

    # ── Run variants ──────────────────────────────────────────────────────────
    samples_dir = _BACKEND_DIR.parent / "docs" / "source_samples"
    samples_dir.mkdir(parents=True, exist_ok=True)

    probe_results = []
    first_winner: Optional[dict] = None

    for variant in variants_to_run:
        v_id = variant["_variant"]
        desc = variant["_description"]
        # Build clean input (strip probe meta-fields)
        actor_input = {k: v for k, v in variant.items() if not k.startswith("_")}
        # Override limit
        for limit_key in ("maxResultsPerQuery", "maxItems"):
            if limit_key in actor_input:
                actor_input[limit_key] = args.limit

        print(f"\n{'─'*55}")
        print(f"[VARIANT {v_id}] {desc}")
        print(f"[INPUT] {json.dumps(actor_input)}")

        t0 = time.monotonic()
        run = None
        try:
            run = client.actor(actor_id).call(run_input=actor_input, timeout_secs=90)
        except Exception as exc:
            print(f"[FAIL] Actor run error: {type(exc).__name__}: {exc}")
            probe_results.append({
                "variant": v_id,
                "input": actor_input,
                "status": "actor_run_error",
                "error": str(exc)[:200],
                "items_count": 0,
            })
            continue

        elapsed = time.monotonic() - t0
        run_status  = run.get("status") if run else "none"
        dataset_id  = run.get("defaultDatasetId") if run else None
        print(f"[RUN] Status={run_status} DatasetId={'YES' if dataset_id else 'NO'} Time={elapsed:.1f}s")

        items = []
        if dataset_id:
            try:
                items = client.dataset(dataset_id).list_items(limit=args.limit).items or []
            except Exception as exc:
                print(f"[WARN] Dataset fetch error: {exc}")

        print(f"[ITEMS] Fetched {len(items)} item(s)")

        # Normalize
        normalized = ok = rejected = 0
        if items:
            first = items[0]
            print(f"[KEYS] First item has {len(first)} keys: {list(first.keys())[:12]}")
            for item in items:
                lead = adapter.normalize_item(item, "probe-search")
                if lead:
                    ok += 1
                    print(f"  [OK] '{lead.business_name}' — conf={lead.source_confidence}")
                else:
                    rejected += 1
                    print(f"  [REJECT] Keys: {list(item.keys())[:6]}")
            normalized = ok
        else:
            print("[NOTE] No items returned for this variant.")

        result = {
            "variant": v_id,
            "description": desc,
            "input": actor_input,
            "status": run_status,
            "dataset_id_present": dataset_id is not None,
            "items_count": len(items),
            "normalized": normalized,
            "rejected": rejected,
            "duration_s": round(elapsed, 1),
            "first_item_keys": list(items[0].keys()) if items else [],
            "sample_items": items[:2],
        }
        probe_results.append(result)

        if len(items) > 0 and first_winner is None:
            first_winner = result
            print(f"\n  *** WINNER: Variant {v_id} produced {len(items)} item(s) ***")

    # ── Save all results ──────────────────────────────────────────────────────
    output_path = samples_dir / "indiamart_probe_results.json"
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(
            {
                "_note":        "Generated by probe_indiamart_actor.py Phase 26",
                "_actor_id":    actor_id,
                "_queries":     queries,
                "_location":    location,
                "_profile":     _PROBE_PROFILE["business_name"],
                "variants":     probe_results,
                "winner":       first_winner["variant"] if first_winner else None,
            },
            f, indent=2, ensure_ascii=False,
        )
    print(f"\n[SAVED] Results → {output_path}")

    # ── Summary ───────────────────────────────────────────────────────────────
    print("\n" + "=" * 65)
    print("PROBE SUMMARY")
    print("=" * 65)
    for r in probe_results:
        status_emoji = "✓" if r.get("items_count", 0) > 0 else "✗"
        print(
            f"  {status_emoji} Variant {r['variant']}: "
            f"items={r.get('items_count', 0)} "
            f"normalized={r.get('normalized', 0)} "
            f"status={r.get('status', '?')} "
            f"({r.get('duration_s', '?')}s)"
        )

    if first_winner:
        print(f"\n[ACTION] Use the input schema from Variant {first_winner['variant']} in production.")
        print(f"         Update APIFY_INDIAMART_INPUT_MODE and build_input() accordingly.")
    else:
        print("\n[WARN] No variant produced results. Possible causes:")
        print("  1. Actor ID is wrong — try a different actor from Apify store")
        print("  2. Queries are too specific for the actor's search index")
        print("  3. Apify account quota exceeded")
        print("  4. IndiaMART API terms changed — actor may be broken")
        print("  See docs/INDIAMART_ZERO_RESULTS_AUDIT.md for diagnosis guidance.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
