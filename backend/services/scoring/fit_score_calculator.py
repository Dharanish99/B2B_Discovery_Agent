"""
Rule-Based FitScore Calculator (SCORE-001).

Computes a deterministic 0–100 score for a qualified lead against
a user's business profile. No ML model. No LLM calls. ADR-004.

Eight weighted factors (weights sum to 100):

  Factor                  Weight  Signal
  ───────────────────────────────────────────────────────────────
  location_match            20    Lead city vs. profile target city
  industry_match            20    Lead category vs. target industries
  service_need_match        20    Category → implied service needs vs. user's services
  contact_availability      15    phone + email presence
  source_confidence         10    google_places > tavily > public_directory > other
  website_presence           5    non-empty website field
  business_size_fit          5    SMB signals in name/category/description
  keyword_relevance          5    profile suggested_keywords in lead text fields
  ───────────────────────────────────────────────────────────────
  TOTAL                    100

Each factor produces a sub-score in {0.0, 0.5, 1.0} (none/partial/full).
The factor contribution = sub_score × weight.
Final score = int(sum(contributions)), clamped to [0, 100].

Usage:
    from services.scoring.fit_score_calculator import calculate_fit_score
    result = calculate_fit_score(lead, business_profile)
    # result = {"score": 87, "factor_breakdown": {"location_match": 20.0, ...}}
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)

# ── Factor weights (must sum to 100) ──────────────────────────────────────────

WEIGHTS: dict[str, int] = {
    "location_match":      20,
    "industry_match":      20,
    "service_need_match":  20,
    "contact_availability": 15,
    "source_confidence":   10,
    "website_presence":     5,
    "business_size_fit":    5,
    "keyword_relevance":    5,
}

assert sum(WEIGHTS.values()) == 100, "Factor weights must sum to 100"

# ── Sub-scores ────────────────────────────────────────────────────────────────

FULL    = 1.0
PARTIAL = 0.5
NONE    = 0.0

# ── Industry synonyms / broad-sector clusters ─────────────────────────────────
# Maps normalised category fragments → broad sector tokens.
# Used to give partial credit when category is in same sector but not exact match.

_SECTOR_MAP: dict[str, str] = {
    # Healthcare & wellness
    "clinic":          "healthcare",
    "hospital":        "healthcare",
    "doctor":          "healthcare",
    "dental":          "healthcare",
    "pharmacy":        "healthcare",
    "medical":         "healthcare",
    "diagnostic":      "healthcare",
    "optician":        "healthcare",
    "physiotherapy":   "healthcare",
    "ayurveda":        "healthcare",
    "wellness":        "healthcare",
    "nursing":         "healthcare",
    "veterinary":      "healthcare",

    # Food & hospitality
    "restaurant":      "food",
    "cafe":            "food",
    "hotel":           "food",
    "bakery":          "food",
    "catering":        "food",
    "bar":             "food",
    "juice":           "food",
    "canteen":         "food",
    "cloud kitchen":   "food",

    # Beauty & wellness services
    "salon":           "beauty",
    "spa":             "beauty",
    "beauty parlour":  "beauty",
    "beauty parlor":   "beauty",
    "grooming":        "beauty",
    "skin care":       "beauty",
    "hair":            "beauty",

    # Education
    "school":          "education",
    "college":         "education",
    "university":      "education",
    "coaching":        "education",
    "tutor":           "education",
    "institute":       "education",
    "academy":         "education",
    "preschool":       "education",
    "daycare":         "education",

    # Retail
    "shop":            "retail",
    "store":           "retail",
    "showroom":        "retail",
    "boutique":        "retail",
    "supermarket":     "retail",
    "mart":            "retail",
    "outlet":          "retail",

    # Professional services
    "accounting":      "professional",
    "ca firm":         "professional",
    "chartered":       "professional",
    "legal":           "professional",
    "lawyer":          "professional",
    "architect":       "professional",
    "consultant":      "professional",
    "finance":         "professional",
    "insurance":       "professional",
    "audit":           "professional",

    # IT & digital
    "software":        "it",
    "tech":            "it",
    "digital":         "it",
    "web":             "it",
    "app":             "it",
    "developer":       "it",
    "agency":          "it",
    "design":          "it",
    "marketing":       "it",
    "media":           "it",
    "seo":             "it",

    # Construction & real estate
    "construction":    "realestate",
    "builder":         "realestate",
    "real estate":     "realestate",
    "property":        "realestate",
    "interior":        "realestate",
    "architect":       "realestate",

    # Manufacturing / industry — Phase 25: greatly expanded for B2B software profiles
    "manufacturer":             "manufacturing",
    "manufacturing":            "manufacturing",
    "factory":                  "manufacturing",
    "industries":               "manufacturing",
    "export":                   "manufacturing",
    "supplier":                 "manufacturing",
    "wholesale":                "manufacturing",
    # CNC & machining
    "cnc":                      "manufacturing",
    "cnc machining":            "manufacturing",
    "machining":                "manufacturing",
    "machine shop":             "manufacturing",
    "machine parts":            "manufacturing",
    "machine tools":            "manufacturing",
    "precision machining":      "manufacturing",
    # Fabrication
    "fabrication":              "manufacturing",
    "fabricator":               "manufacturing",
    "fabricators":              "manufacturing",
    "metal fabrication":        "manufacturing",
    "steel fabrication":        "manufacturing",
    # Sheet metal
    "sheet metal":              "manufacturing",
    "sheet metal works":        "manufacturing",
    "sheet metal fabrication":  "manufacturing",
    # Mold & die
    "mold":                     "manufacturing",
    "mould":                    "manufacturing",
    "mold maker":               "manufacturing",
    "mould maker":              "manufacturing",
    "mold manufacturer":        "manufacturing",
    "mould manufacturer":       "manufacturing",
    "die maker":                "manufacturing",
    "die casting":              "manufacturing",
    "tool room":                "manufacturing",
    "tooling":                  "manufacturing",
    # Precision & engineering
    "precision engineering":    "manufacturing",
    "engineering works":        "manufacturing",
    "engineering services":     "manufacturing",
    "mechanical engineering":   "manufacturing",
    "mechanical works":         "manufacturing",
    # Automotive
    "automotive":               "manufacturing",
    "automotive component":     "manufacturing",
    "auto component":           "manufacturing",
    "auto parts":               "manufacturing",
    "automobile":               "manufacturing",
    "vehicle component":        "manufacturing",
    # Industrial equipment
    "industrial equipment":     "manufacturing",
    "industrial automation":    "manufacturing",
    "industrial machinery":     "manufacturing",
    "plant equipment":          "manufacturing",
    # Product design & casting
    "product design":           "manufacturing",
    "casting":                  "manufacturing",
    "foundry":                  "manufacturing",
    "injection molding":        "manufacturing",
    "injection moulding":       "manufacturing",
    "plastic molding":          "manufacturing",
    "plastic moulding":         "manufacturing",
    "metal works":              "manufacturing",
    "metal work":               "manufacturing",
    # Miscellaneous industry
    "component":                "manufacturing",
    "components":               "manufacturing",
    "parts manufacturer":       "manufacturing",
    "oem":                      "manufacturing",

    # Transport & logistics
    "transport":       "logistics",
    "logistics":       "logistics",
    "courier":         "logistics",
    "cargo":           "logistics",
    "travel":          "logistics",
    "tour":            "logistics",
}

# ── Service-need heuristic table ──────────────────────────────────────────────
# Maps broad sector → list of services typically needed by businesses in that sector.
# Used to check if the user's services match what the lead's sector likely needs.

_SERVICE_NEED_MAP: dict[str, list[str]] = {
    "healthcare": [
        "website", "web", "seo", "digital marketing", "instagram", "social media",
        "google ads", "facebook ads", "appointment", "crm", "branding",
    ],
    "food": [
        "website", "web", "seo", "digital marketing", "instagram", "social media",
        "google ads", "food delivery", "zomato", "swiggy", "branding", "photography",
    ],
    "beauty": [
        "website", "web", "seo", "digital marketing", "instagram", "social media",
        "google ads", "branding", "photography", "portfolio",
    ],
    "education": [
        "website", "web", "seo", "digital marketing", "lms", "online courses",
        "social media", "google ads", "crm", "student management",
    ],
    "retail": [
        "website", "web", "ecommerce", "seo", "digital marketing", "instagram",
        "social media", "google ads", "inventory", "pos",
    ],
    "professional": [
        "website", "web", "seo", "digital marketing", "crm", "linkedin",
        "branding", "content", "email marketing",
    ],
    "it": [
        "seo", "digital marketing", "content marketing", "linkedin",
        "social media", "branding", "website audit",
    ],
    "realestate": [
        "website", "web", "seo", "digital marketing", "instagram", "social media",
        "google ads", "virtual tour", "photography", "crm",
    ],
    "manufacturing": [
        # Traditional B2B marketing/web needs (existing)
        "website", "web", "seo", "b2b marketing", "linkedin", "branding",
        "catalogue", "product photography", "export marketing",
        # Phase 25: CAD / design automation / engineering software needs
        "cad", "cad software", "2d drafting", "3d modeling", "3d model",
        "cam", "cnc programming", "cnc software", "manufacturing drawing",
        "engineering drawing", "technical drawing", "design automation",
        "mold design", "sheet metal design", "product design software",
        "design collaboration", "drawing automation",
        # ERP / production management
        "erp", "inventory software", "production planning", "workflow automation",
        "quality management", "maintenance software", "plm", "bill of materials",
        "bom", "mrp", "manufacturing execution",
        # Other B2B software/tools manufacturing companies need
        "machine-ready files", "nc code", "g-code", "cad cam",
        "industrial automation software", "automation software",
        "digital twin", "simulation software",
    ],
    "logistics": [
        "website", "web", "seo", "digital marketing", "google ads",
        "tracking", "crm", "branding",
    ],
}

# ── Enterprise / national-chain signals ───────────────────────────────────────
# Presence of these tokens in the lead's text suggests a large company (not SMB target).

_ENTERPRISE_SIGNALS = frozenset([
    "pvt ltd", "private limited", "ltd", "corporation", "inc",
    "national", "pan india", "franchise", "chain",
    "amazon", "flipkart", "walmart", "tata", "reliance", "infosys", "wipro",
])

_SMB_SIGNALS = frozenset([
    "local", "family", "boutique", "small", "independent", "proprietor",
    "sole", "home based", "home-based",
])


# ── Helper utilities ──────────────────────────────────────────────────────────

def _normalise(text: Optional[str]) -> str:
    """Lowercase + strip. Returns '' if None."""
    return (text or "").lower().strip()


def _tokenise(text: Optional[str]) -> list[str]:
    """Split normalised text into words."""
    return _normalise(text).split()


def _sector_of(category: Optional[str]) -> Optional[str]:
    """
    Map a category string to a broad sector using _SECTOR_MAP.
    Returns None if no match found.
    """
    cat = _normalise(category)
    if not cat:
        return None
    for fragment, sector in _SECTOR_MAP.items():
        if fragment in cat:
            return sector
    return None


# ── Eight factor evaluators ───────────────────────────────────────────────────

def _score_location(lead: dict, profile: dict) -> float:
    """
    Location match (weight 20).
    Full (1.0): lead city token appears in target_location.
    Partial (0.5): lead state token appears in target_location.
    Zero otherwise.
    """
    lead_location    = _normalise(lead.get("location") or lead.get("address") or "")
    target_location  = _normalise(
        profile.get("target_location")
        or profile.get("location")
        or ""
    )
    if not lead_location or not target_location:
        return NONE

    lead_tokens   = _tokenise(lead_location)
    target_tokens = _tokenise(target_location)

    # Full match: any lead token appears in target
    for tok in lead_tokens:
        if len(tok) > 2 and tok in target_tokens:
            return FULL

    # Partial match: shared tokens across longer strings (state-level overlap)
    overlap = set(lead_tokens) & set(target_tokens)
    meaningful = [t for t in overlap if len(t) > 2]
    if meaningful:
        return PARTIAL

    return NONE


def _score_industry(lead: dict, profile: dict) -> float:
    """
    Industry / category match (weight 20).
    Full (1.0): lead category (or its sector) exactly appears in target_industries.
    Partial (0.5): lead sector matches sector of any target industry.
    Zero otherwise.
    """
    lead_category    = _normalise(lead.get("category") or "")
    target_industries = [
        _normalise(i) for i in (profile.get("target_industries") or [])
    ]

    if not lead_category or not target_industries:
        return NONE

    # Full: exact token match
    for ind in target_industries:
        if ind in lead_category or lead_category in ind:
            return FULL

    # Partial: sector-level match
    lead_sector = _sector_of(lead_category)
    if lead_sector:
        for ind in target_industries:
            ind_sector = _sector_of(ind)
            if ind_sector and ind_sector == lead_sector:
                return PARTIAL

    return NONE


def _score_service_need(lead: dict, profile: dict) -> float:
    """
    Service need match (weight 20).
    Checks whether the lead's sector typically needs the user's services.
    Full (1.0): 2+ service tokens found in sector's need list.
    Partial (0.5): 1 service token found.
    Zero: no match or sector unknown.
    """
    lead_category = _normalise(lead.get("category") or "")
    sector        = _sector_of(lead_category)
    if not sector:
        return NONE

    need_list  = _SERVICE_NEED_MAP.get(sector, [])
    if not need_list:
        return NONE

    # Gather user's services (check multiple field names for compatibility)
    user_services = (
        profile.get("services_offered")
        or profile.get("services")
        or []
    )
    user_service_text = " ".join(_normalise(s) for s in user_services)

    matches = sum(1 for need in need_list if need in user_service_text)

    if matches >= 2:
        return FULL
    if matches == 1:
        return PARTIAL
    return NONE


def _score_contact(lead: dict, _profile: dict) -> float:
    """
    Contact availability (weight 15).
    Full (1.0): both phone AND email present.
    Partial (0.5): exactly one present.
    Zero: neither present.
    """
    phone = bool((lead.get("phone") or "").strip())
    email = bool((lead.get("email") or "").strip())
    if phone and email:
        return FULL
    if phone or email:
        return PARTIAL
    return NONE


def _score_source_confidence(lead: dict, _profile: dict) -> float:
    """
    Source confidence (weight 10).
    Base score from source_type, adjusted by confidence_level field.
    """
    source_type = _normalise(lead.get("source_type") or "")
    base: float
    if source_type == "google_places":
        base = 1.0
    elif source_type == "tavily":
        base = 0.75
    elif source_type == "public_directory":
        base = 0.5
    else:
        base = 0.25

    # Adjust by confidence_level if available (from enrichment)
    conf = _normalise(lead.get("confidence_level") or "")
    bonus: float = 0.0   # always initialised — guards against UnboundLocalError
    if conf == "high":
        bonus = 0.0   # Already included in source signal
    elif conf == "medium":
        bonus = 0.0
    elif conf == "low":
        base = max(base - 0.25, 0.0)
    # else: unknown confidence — no adjustment

    return min(base + bonus, 1.0)


def _score_website(lead: dict, _profile: dict) -> float:
    """
    Website / social presence (weight 5).
    Full (1.0): non-empty website field.
    Zero otherwise.
    """
    website = (lead.get("website") or "").strip()
    return FULL if website else NONE


def _score_business_size(lead: dict, _profile: dict) -> float:
    """
    Business size fit (weight 5).
    SMB signals → 1.0, enterprise signals → 0.0, ambiguous → 0.5.
    """
    combined = " ".join([
        _normalise(lead.get("business_name")),
        _normalise(lead.get("category")),
        _normalise(lead.get("description")),
    ])

    has_enterprise = any(sig in combined for sig in _ENTERPRISE_SIGNALS)
    has_smb        = any(sig in combined for sig in _SMB_SIGNALS)

    if has_enterprise and not has_smb:
        return NONE
    if has_smb:
        return FULL
    # No strong signal — assume SMB (most local businesses are)
    return PARTIAL


def _score_keywords(lead: dict, profile: dict) -> float:
    """
    Keyword relevance (weight 5).
    Checks profile.suggested_keywords against lead text fields.
    Full (1.0): 2+ keywords matched.
    Partial (0.5): 1 keyword matched.
    Zero: none matched.
    """
    keywords = [
        _normalise(k) for k in (profile.get("suggested_keywords") or [])
    ]
    if not keywords:
        return NONE

    lead_text = " ".join([
        _normalise(lead.get("business_name")),
        _normalise(lead.get("category")),
        _normalise(lead.get("description")),
    ])

    matches = sum(1 for kw in keywords if kw and kw in lead_text)

    if matches >= 2:
        return FULL
    if matches == 1:
        return PARTIAL
    return NONE


# ── Public interface ──────────────────────────────────────────────────────────

_FACTOR_EVALUATORS = [
    ("location_match",       _score_location),
    ("industry_match",       _score_industry),
    ("service_need_match",   _score_service_need),
    ("contact_availability", _score_contact),
    ("source_confidence",    _score_source_confidence),
    ("website_presence",     _score_website),
    ("business_size_fit",    _score_business_size),
    ("keyword_relevance",    _score_keywords),
]


def calculate_fit_score(lead: dict, business_profile: dict) -> dict:
    """
    Calculate the FitScore for a single qualified lead against a business profile.

    This function is deterministic: identical inputs always produce identical outputs.

    Args:
        lead:             Qualified lead dict (from qualified_leads table row).
        business_profile: Business profile dict (from business_profiles table row).

    Returns:
        {
            "score": int (0–100),
            "factor_breakdown": {
                "location_match":       float,  # weighted contribution (0–20)
                "industry_match":       float,  # weighted contribution (0–20)
                "service_need_match":   float,  # weighted contribution (0–20)
                "contact_availability": float,  # weighted contribution (0–15)
                "source_confidence":    float,  # weighted contribution (0–10)
                "website_presence":     float,  # weighted contribution (0–5)
                "business_size_fit":    float,  # weighted contribution (0–5)
                "keyword_relevance":    float,  # weighted contribution (0–5)
            }
        }

    Never raises. If any factor evaluator throws, it is caught per-factor and
    treated as NONE (0.0) contribution.
    """
    # Normalise profile: handle both ai_profile_json and raw field layouts
    profile = business_profile.get("ai_profile_json") or business_profile

    breakdown: dict[str, float] = {}
    total: float = 0.0

    for factor_name, evaluator in _FACTOR_EVALUATORS:
        weight = WEIGHTS[factor_name]
        try:
            sub_score    = evaluator(lead, profile)
            contribution = sub_score * weight
        except Exception as exc:
            logger.warning(
                "[fit_score] Factor '%s' raised %s — treating as 0",
                factor_name, exc,
            )
            contribution = 0.0

        breakdown[factor_name] = round(contribution, 2)
        total += contribution

    score = int(min(max(round(total), 0), 100))

    logger.debug(
        "[fit_score] lead='%s' score=%d breakdown=%s",
        lead.get("business_name", "?"), score, breakdown,
    )
    return {"score": score, "factor_breakdown": breakdown}
