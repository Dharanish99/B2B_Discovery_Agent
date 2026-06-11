"""
Duplicate Detector (QUAL-002).

Groups raw leads that represent the same real-world business using five
detection signals in priority order:
  1. Exact phone match
  2. Exact website domain match (skipping generic aggregator domains)
  3. Name + location fuzzy match (difflib.SequenceMatcher ≥ 0.82)
  4. Shared Google Places place_id
  5. Address similarity (SequenceMatcher ≥ 0.75 + name ≥ 0.60)

Uses Union-Find (disjoint set) for efficient O(N) grouping on exact signals
and bucket-limited fuzzy comparisons to avoid O(N²).

No external fuzzy-match libraries — difflib only (Python stdlib). ADR-004.

Every lead appears in exactly one DuplicateGroup.
Singletons form a group of size 1 with their own unique group_id.
"""

from __future__ import annotations

import logging
import re
import string
import uuid
from difflib import SequenceMatcher
from urllib.parse import urlparse

from schemas.qualification_schemas import DuplicateGroup

logger = logging.getLogger(__name__)

# ── Generic aggregator domains — never group two leads just by sharing these ──
GENERIC_DOMAINS: set[str] = {
    "justdial.com", "sulekha.com", "yellowpages.co.in",
    "indiamart.com", "tradeindia.com", "exportersindia.com",
    "google.com", "maps.google.com", "yelp.com", "tripadvisor.com",
    "facebook.com", "instagram.com", "twitter.com", "linkedin.com",
}

# Address noise words stripped before similarity comparison
ADDRESS_NOISE: set[str] = {
    "near", "opp", "opposite", "next", "to", "floor", "flat", "no",
    "plot", "door", "above", "below", "behind", "beside", "adjacent",
}


# ── Union-Find ────────────────────────────────────────────────────────────────

class _UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]  # path compression
            x = self.parent[x]
        return x

    def union(self, x: int, y: int) -> None:
        px, py = self.find(x), self.find(y)
        if px != py:
            self.parent[px] = py


# ── Normalisation helpers ─────────────────────────────────────────────────────

def _norm_phone(phone: str | None) -> str:
    """Strip all non-digit characters. Returns '' if result is < 10 digits."""
    if not phone:
        return ""
    digits = re.sub(r"\D", "", phone)
    return digits if len(digits) >= 10 else ""


def _norm_domain(url: str | None) -> str:
    """Extract bare domain (no www.) from a URL. Returns '' on failure."""
    if not url:
        return ""
    try:
        parsed = urlparse(url if url.startswith("http") else "http://" + url)
        domain = parsed.netloc.lower()
        if domain.startswith("www."):
            domain = domain[4:]
        # Strip port if present
        domain = domain.split(":")[0]
        return domain
    except Exception:
        return ""


def _norm_name(name: str | None) -> str:
    """Lowercase, strip punctuation, collapse whitespace."""
    if not name:
        return ""
    text = name.lower()
    text = text.translate(str.maketrans("", "", string.punctuation))
    return " ".join(text.split())


def _norm_location(loc: str | None) -> str:
    """Same as _norm_name."""
    return _norm_name(loc)


def _norm_address(addr: str | None) -> str:
    """Normalise and remove noise words."""
    if not addr:
        return ""
    text = addr.lower()
    text = text.translate(str.maketrans("", "", string.punctuation))
    tokens = [t for t in text.split() if t not in ADDRESS_NOISE]
    return " ".join(tokens)


def _location_shares_token(loc_a: str, loc_b: str) -> bool:
    """Return True if the two normalised location strings share at least one token."""
    if not loc_a or not loc_b:
        return False
    tokens_a = set(loc_a.split())
    tokens_b = set(loc_b.split())
    return bool(tokens_a & tokens_b)


def _ratio(a: str, b: str) -> float:
    """Safe SequenceMatcher ratio — returns 0.0 on any exception."""
    if not a or not b:
        return 0.0
    try:
        return SequenceMatcher(None, a, b).ratio()
    except Exception:
        return 0.0


# ── Main detector ─────────────────────────────────────────────────────────────

def detect_duplicates(leads: list[dict]) -> list[DuplicateGroup]:
    """
    Group leads that represent the same real-world business.

    Returns one DuplicateGroup per group (including singletons).
    Every lead appears in exactly one group.

    Args:
        leads: Filtered raw lead dicts (already passed irrelevance filter).

    Returns:
        list[DuplicateGroup]
    """
    n = len(leads)
    if n == 0:
        return []

    uf = _UnionFind(n)

    # Precompute normalised values
    phones    = [_norm_phone(lead.get("phone")) for lead in leads]
    domains   = [_norm_domain(lead.get("website") or lead.get("source_url")) for lead in leads]
    names     = [_norm_name(lead.get("business_name")) for lead in leads]
    locations = [_norm_location(lead.get("resolved_location") or lead.get("location")) for lead in leads]
    addresses = [_norm_address(lead.get("address")) for lead in leads]
    place_ids = [lead.get("api_place_id") or "" for lead in leads]

    # Track which signals triggered each union (keyed by (min, max) pair)
    pair_signals: dict[tuple[int, int], list[str]] = {}

    def _record_signal(i: int, j: int, signal: str) -> None:
        key = (min(i, j), max(i, j))
        pair_signals.setdefault(key, []).append(signal)

    # ── Signal 1: Exact phone match ───────────────────────────────────────────
    phone_index: dict[str, list[int]] = {}
    for idx, phone in enumerate(phones):
        if phone:
            phone_index.setdefault(phone, []).append(idx)
    for phone, idxs in phone_index.items():
        for k in range(1, len(idxs)):
            _record_signal(idxs[0], idxs[k], "phone")
            uf.union(idxs[0], idxs[k])

    # ── Signal 2: Exact website domain match (skip generic domains) ───────────
    domain_index: dict[str, list[int]] = {}
    for idx, domain in enumerate(domains):
        if domain and domain not in GENERIC_DOMAINS:
            domain_index.setdefault(domain, []).append(idx)
    for domain, idxs in domain_index.items():
        for k in range(1, len(idxs)):
            _record_signal(idxs[0], idxs[k], "domain")
            uf.union(idxs[0], idxs[k])

    # ── Signal 4: Shared Google Places place_id ───────────────────────────────
    # (Checked before fuzzy signals — it's an exact external identifier)
    place_index: dict[str, list[int]] = {}
    for idx, pid in enumerate(place_ids):
        if pid:
            place_index.setdefault(pid, []).append(idx)
    for pid, idxs in place_index.items():
        for k in range(1, len(idxs)):
            _record_signal(idxs[0], idxs[k], "place_id")
            uf.union(idxs[0], idxs[k])

    # ── Signal 3: Name + location fuzzy match ─────────────────────────────────
    # Bucket by first 3 chars of normalised name to limit comparisons
    name_buckets: dict[str, list[int]] = {}
    for idx, name in enumerate(names):
        bucket = name[:3] if len(name) >= 3 else name
        name_buckets.setdefault(bucket, []).append(idx)

    for bucket_idxs in name_buckets.values():
        for a in range(len(bucket_idxs)):
            for b in range(a + 1, len(bucket_idxs)):
                i, j = bucket_idxs[a], bucket_idxs[b]
                if uf.find(i) == uf.find(j):
                    continue  # already grouped
                name_r = _ratio(names[i], names[j])
                if name_r >= 0.80:
                    if _location_shares_token(locations[i], locations[j]):
                        _record_signal(i, j, "name_location")
                        uf.union(i, j)

    # ── Signal 5: Address similarity (only if name also partially matches) ────
    # Bucket by first locality token to limit comparisons
    loc_buckets: dict[str, list[int]] = {}
    for idx, loc in enumerate(locations):
        tokens = loc.split()
        bucket = tokens[0] if tokens else "__no_loc__"
        loc_buckets.setdefault(bucket, []).append(idx)

    for bucket_idxs in loc_buckets.values():
        for a in range(len(bucket_idxs)):
            for b in range(a + 1, len(bucket_idxs)):
                i, j = bucket_idxs[a], bucket_idxs[b]
                if uf.find(i) == uf.find(j):
                    continue
                if not addresses[i] or not addresses[j]:
                    continue
                name_r = _ratio(names[i], names[j])
                if name_r < 0.60:
                    continue  # name too different — address alone insufficient
                addr_r = _ratio(addresses[i], addresses[j])
                if addr_r >= 0.75:
                    _record_signal(i, j, "address")
                    uf.union(i, j)

    # ── Collect groups ────────────────────────────────────────────────────────
    root_to_members: dict[int, list[int]] = {}
    for idx in range(n):
        root = uf.find(idx)
        root_to_members.setdefault(root, []).append(idx)

    groups: list[DuplicateGroup] = []
    for root, members in root_to_members.items():
        group_id = str(uuid.uuid4())
        member_ids = [str(leads[i]["id"]) for i in members]

        # Gather merge signals for this group
        all_signals: set[str] = set()
        for a in range(len(members)):
            for b in range(a + 1, len(members)):
                key = (min(members[a], members[b]), max(members[a], members[b]))
                for sig in pair_signals.get(key, []):
                    all_signals.add(sig)

        # Source types across all members
        source_types = sorted({
            leads[i].get("source_type", "unknown") for i in members
        })

        # Canonical = highest confidence, then preferred source, then quality score
        canonical_idx = _select_canonical_idx(members, leads)
        canonical_id  = str(leads[canonical_idx]["id"])

        groups.append(DuplicateGroup(
            group_id      = group_id,
            canonical_id  = canonical_id,
            member_ids    = member_ids,
            merge_signals = sorted(all_signals),
            source_types  = source_types,
        ))

    logger.debug(
        "[dedup] detect_duplicates: %d leads → %d groups (%d duplicates removed)",
        n, len(groups), n - len(groups),
    )
    return groups


# ── Canonical selection ───────────────────────────────────────────────────────

_CONFIDENCE_RANK = {"high": 3, "medium": 2, "low": 1}
_SOURCE_RANK = {"google_places": 3, "tavily": 2, "public_web": 1}


def _select_canonical_idx(member_indices: list[int], leads: list[dict]) -> int:
    """
    From a list of lead indices, return the index of the canonical lead.
    Priority: confidence (HIGH>MEDIUM>LOW), then source type preference,
    then website_quality_score descending.
    """
    def _key(idx: int) -> tuple:
        lead = leads[idx]
        conf  = _CONFIDENCE_RANK.get(lead.get("confidence_level") or "low", 1)
        src   = _SOURCE_RANK.get(lead.get("source_type") or "", 0)
        score = lead.get("website_quality_score") or 0
        return (conf, src, score)

    return max(member_indices, key=_key)
