"""Print a compact backend trace for one search.

Usage:
  python backend/scripts/print_search_trace.py SEARCH_ID
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.observability.search_trace_service import get_search_trace_service  # noqa: E402


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python backend/scripts/print_search_trace.py SEARCH_ID")
        return 2

    search_id = sys.argv[1]
    trace = get_search_trace_service()
    summary = trace.build_trace_summary(search_id)
    events, total = trace.get_events_for_search(search_id, limit=50, offset=0)

    print(f"Search trace: {search_id}")
    print(f"Events: {total}")
    print()

    print("Summary")
    print(f"  Search type: {summary.get('search_type')}")
    print(f"  Search mode: {summary.get('search_mode')}")
    print(f"  Selected: {', '.join(summary.get('selected_sources') or []) or '(none)'}")
    print()

    warnings = summary.get("main_warnings") or []
    if warnings:
        print("Warnings")
        for warning in warnings:
            print(f"  - {warning}")
        print()

    skipped = summary.get("skipped_sources") or []
    if skipped:
        print("Skipped sources")
        for item in skipped:
            print(f"  - {item.get('source')}: {item.get('reason')}")
        print()

    providers = summary.get("provider_results") or {}
    if providers:
        print("Provider results")
        for source, result in providers.items():
            print(f"  - {source}: {result.get('status')} raw={result.get('raw_items') or result.get('raw')} normalized={result.get('normalized')}")
        print()

    print("Scoring")
    scoring = summary.get("scoring") or {}
    print(
        "  hot={hot} warm={warm} low={low_priority} not_relevant={not_relevant} max={max_score}".format(
            **{k: scoring.get(k, 0) for k in ["hot", "warm", "low_priority", "not_relevant", "max_score"]}
        )
    )
    print()

    print("Last events")
    for event in events[-50:]:
        print(f"  {event.get('event_index'):>3} [{event.get('severity')}] {event.get('stage')}: {event.get('message')}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
