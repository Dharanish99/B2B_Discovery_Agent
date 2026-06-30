"""
Phase 25 Regression Tests — FitScore Sector Mapping & Service Need Mapping.

Validates:
1. CNC machining leads now get industry_match > 0 for manufacturing profiles
2. Mold manufacturers now get positive sector mapping
3. Fabrication companies correctly map to manufacturing sector
4. CAD/ERP/design services now score positively for manufacturing buyers
5. Training institutes and competitor software vendors don't get incorrectly high scores
"""

import pytest
from services.scoring.fit_score_calculator import calculate_fit_score, _sector_of as _map_to_sector
from services.scoring.label_assigner import assign_label


# ── Test helpers ──────────────────────────────────────────────────────────────

def _cad_profile():
    """DesignForge CAD Solutions — the canonical test profile."""
    return {
        "target_location": "Coimbatore",
        "target_industries": [
            "Manufacturing", "CNC machining", "fabrication",
            "automotive components", "sheet metal", "mold and die manufacturing"
        ],
        "services_offered": [
            "CAD software", "2D drafting software", "3D modeling software",
            "CNC design file preparation", "manufacturing drawing automation",
            "mold design software"
        ],
        "target_customer_types": [
            "CNC machining companies", "fabrication workshops",
            "mold manufacturers", "automotive component manufacturers"
        ],
        "target_client_types": [
            "CNC machining companies", "fabrication workshops",
            "mold manufacturers", "automotive component manufacturers"
        ],
        "suggested_keywords": [
            "cnc machining companies coimbatore",
            "fabrication companies coimbatore",
            "mold manufacturers coimbatore",
        ],
    }


def _lead(
    business_name="Sri Ram CNC Works",
    category="cnc machining",
    location="Coimbatore",
    phone="+91-9876543210",
    email="",
    website="https://sriramcnc.com",
    source_type="google_places",
    description="CNC machining and precision engineering works in Coimbatore",
):
    return {
        "business_name": business_name,
        "category": category,
        "location": location,
        "phone": phone,
        "email": email,
        "website": website,
        "source_type": source_type,
        "confidence_level": "medium",
        "description": description,
        "source_url": "https://example.com",
    }


# ── Test: Sector mapping expansion (OBJ 4) ───────────────────────────────────

class TestManufacturingSectorMapping:
    """Validate all newly added manufacturing categories map to 'manufacturing' sector."""

    @pytest.mark.parametrize("category", [
        "cnc machining",
        "cnc",
        "fabrication",
        "fabricator",
        "sheet metal",
        "sheet metal fabrication",
        "mold manufacturer",
        "mould manufacturer",
        "mold maker",
        "die maker",
        "tool room",
        "precision engineering",
        "engineering works",
        "automotive component",
        "auto component",
        "industrial equipment",
        "casting",
        "foundry",
        "injection molding",
        "injection moulding",
        "plastic molding",
        "metal works",
        "mechanical engineering",
        "industrial automation",
        "oem",
        "manufacturer",
        "manufacturing",
    ])
    def test_category_maps_to_manufacturing(self, category):
        sector = _map_to_sector(category)
        assert sector == "manufacturing", (
            f"Category '{category}' must map to sector 'manufacturing', got: '{sector}'"
        )


# ── Test: FitScore industry_match for manufacturing buyers ────────────────────

class TestManufacturingBuyerFitScore:
    """
    Validate that manufacturing buyer leads now get positive industry_match
    and service_need_match when profile includes CAD/design software services.
    """

    def test_cnc_machining_lead_gets_positive_industry_match(self):
        result = calculate_fit_score(_lead(category="cnc machining"), _cad_profile())
        fb = result["factor_breakdown"]
        assert fb["industry_match"] > 0, (
            f"CNC machining lead must get positive industry_match. "
            f"Got industry_match={fb['industry_match']}"
        )

    def test_fabrication_lead_gets_positive_industry_match(self):
        result = calculate_fit_score(
            _lead(category="fabrication", business_name="ABC Fabrication Works"),
            _cad_profile()
        )
        fb = result["factor_breakdown"]
        assert fb["industry_match"] > 0, (
            f"Fabrication lead must get positive industry_match. Got {fb['industry_match']}"
        )

    def test_mold_manufacturer_gets_positive_industry_match(self):
        result = calculate_fit_score(
            _lead(category="mold manufacturer", business_name="Mold Masters Coimbatore"),
            _cad_profile()
        )
        fb = result["factor_breakdown"]
        assert fb["industry_match"] > 0, (
            f"Mold manufacturer must get positive industry_match. Got {fb['industry_match']}"
        )

    def test_cad_service_need_match_for_manufacturing_buyer(self):
        """CAD software service should score positively for manufacturing sector leads."""
        result = calculate_fit_score(
            _lead(category="manufacturer", business_name="Industrial Products Ltd"),
            _cad_profile()
        )
        fb = result["factor_breakdown"]
        assert fb["service_need_match"] > 0, (
            f"Manufacturing buyer with CAD profile must get positive service_need_match. "
            f"Got service_need_match={fb['service_need_match']}"
        )

    def test_full_match_cnc_lead_scores_at_least_low_priority(self):
        """
        A CNC machining company in target city with phone + website
        MUST score at least Low Priority (>=50) after Phase 25 fix.
        Pre-fix: all manufacturing leads scored ~42 (not_relevant).
        """
        result = calculate_fit_score(
            _lead(
                category="cnc machining",
                location="Coimbatore",
                phone="+91-9876543210",
                email="info@cncworks.com",
                website="https://cncworks.com",
                source_type="google_places",
            ),
            _cad_profile()
        )
        score = result["score"]
        label = assign_label(score)
        assert score >= 50, (
            f"CNC machining lead with full contact/location should score >= 50. "
            f"Got score={score}, label={label}, breakdown={result['factor_breakdown']}"
        )

    def test_mold_manufacturer_with_website_scores_at_least_50(self):
        result = calculate_fit_score(
            _lead(
                category="mold manufacturer",
                location="Coimbatore",
                phone="+91-9988776655",
                email="",
                website="https://moldmasters.com",
                source_type="google_places",
            ),
            _cad_profile()
        )
        assert result["score"] >= 50, (
            f"Mold manufacturer should score >= 50. "
            f"Got score={result['score']}, breakdown={result['factor_breakdown']}"
        )

    def test_training_institute_does_not_score_high(self):
        """AutoCAD training institute must NOT be treated as a warm/hot lead."""
        result = calculate_fit_score(
            _lead(
                category="education",
                business_name="AutoCAD Institute Coimbatore",
                description="AutoCAD training institute offering CAD courses",
                phone="+91-9876543210",
                website="https://cadtraining.com",
            ),
            _cad_profile()
        )
        score = result["score"]
        label = assign_label(score)
        # Education sector should not be warm/hot for a CAD software company
        assert label not in ("hot_lead", "warm_lead"), (
            f"Training institute must not be Warm/Hot. Got score={score}, label={label}"
        )

    def test_competitor_cad_software_vendor_is_not_ideal_buyer(self):
        """A CAD software company is NOT an ideal buyer for another CAD company."""
        result = calculate_fit_score(
            _lead(
                category="software",
                business_name="CAD Solutions Pro",
                description="CAD software development company",
                phone="+91-9876543210",
                website="https://cadsolutionspro.com",
            ),
            _cad_profile()
        )
        score = result["score"]
        label = assign_label(score)
        # Software vendors are not buyers — should stay lower priority
        # (They don't match manufacturing industry target)
        assert label not in ("hot_lead",), (
            f"Competitor CAD software vendor must not be Hot Lead. Got score={score}, label={label}"
        )


# ── Test: Existing clinic scenario still works ────────────────────────────────

class TestExistingClinicScenarioUnchanged:
    """Validate the existing digital marketing → clinic scenario still works correctly."""

    def _dm_profile(self):
        return {
            "target_location": "Coimbatore",
            "target_industries": ["clinic", "healthcare", "salon", "beauty"],
            "services_offered": ["SEO", "digital marketing", "website development", "instagram"],
            "target_customer_types": ["clinics", "salons", "restaurants"],
            "target_client_types": ["clinics", "salons", "restaurants"],
            "suggested_keywords": ["SEO", "clinic", "salon"],
        }

    def test_clinic_with_matching_profile_scores_high(self):
        """Dental clinic + digital marketing profile → should be Hot Lead."""
        result = calculate_fit_score(
            {
                "business_name": "Sri Murugan Dental Clinic",
                "category": "clinic",
                "location": "Coimbatore",
                "phone": "+91-9876543210",
                "email": "dr@srimurugan.com",
                "website": "https://srimurugan.com",
                "source_type": "google_places",
                "confidence_level": "high",
                "description": "A local dental clinic in Coimbatore",
                "source_url": "https://example.com",
            },
            self._dm_profile()
        )
        assert result["score"] >= 85, (
            f"Perfect clinic match should be Hot Lead. Got {result['score']}"
        )
