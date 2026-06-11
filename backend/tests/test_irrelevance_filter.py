"""
Tests for services/qualification/irrelevance_filter.py (QUAL-001).

All tests are offline — no DB, no AI, no network calls.
"""

import os
import pytest

os.environ.setdefault("SUPABASE_URL", "https://placeholder.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "placeholder-service-role-key")
os.environ.setdefault("SUPABASE_ANON_KEY", "placeholder-anon-key")
os.environ.setdefault("SUPABASE_JWT_SECRET", "placeholder-jwt-secret")
os.environ.setdefault("GOOGLE_PLACES_API_KEY", "placeholder-google-key")
os.environ.setdefault("TAVILY_API_KEY", "placeholder-tavily-key")

from config.settings import get_settings
get_settings.cache_clear()

from schemas.qualification_schemas import FilterReason
from services.qualification.irrelevance_filter import filter_raw_leads


# ── Helpers ───────────────────────────────────────────────────────────────────

def _lead(**kwargs) -> dict:
    """Build a minimal lead dict with sensible defaults."""
    return {
        "id":              kwargs.get("id", "test-id-001"),
        "business_name":   kwargs.get("business_name", "Valid Business Pvt Ltd"),
        "category":        kwargs.get("category", ""),
        "location":        kwargs.get("location", "Coimbatore"),
        "resolved_location": kwargs.get("resolved_location", ""),
        "description":     kwargs.get("description", ""),
        "enriched_description": kwargs.get("enriched_description", ""),
        "confidence_level": kwargs.get("confidence_level", "medium"),
        "phone":           kwargs.get("phone", "9876543210"),
        "website":         kwargs.get("website", ""),
        "source_type":     kwargs.get("source_type", "google_places"),
    }


def _settings(min_confidence: str = "low"):
    class _S:
        QUALIFICATION_MIN_CONFIDENCE = min_confidence
    return _S()


TARGET_LOCATION = "Coimbatore"


# ── Rule 1: No business name ──────────────────────────────────────────────────

class TestNoBusinessName:

    def test_empty_business_name_filtered(self):
        lead = _lead(id="a1", business_name="")
        passed, filtered = filter_raw_leads(
            [lead], TARGET_LOCATION, [], _settings()
        )
        assert len(passed) == 0
        assert filtered[0][1] == FilterReason.NO_BUSINESS_NAME

    def test_single_char_name_filtered(self):
        lead = _lead(id="a2", business_name="X")
        passed, filtered = filter_raw_leads([lead], TARGET_LOCATION, [], _settings())
        assert filtered[0][1] == FilterReason.NO_BUSINESS_NAME

    def test_valid_name_passes(self):
        lead = _lead(id="a3", business_name="ABC Traders")
        passed, filtered = filter_raw_leads([lead], TARGET_LOCATION, [], _settings())
        assert len(passed) == 1
        assert len(filtered) == 0


# ── Rule 2: Job posting ───────────────────────────────────────────────────────

class TestJobPosting:

    def test_walkin_interview_freshers_filtered(self):
        lead = _lead(
            id="b1",
            business_name="Walk-In Interview for Freshers",
            description="Experience required: 0-1 years. Salary: 15000",
        )
        passed, filtered = filter_raw_leads([lead], TARGET_LOCATION, [], _settings())
        assert any(r == FilterReason.JOB_POSTING for _, r in filtered)

    def test_single_job_signal_passes(self):
        # Only one signal (not 2+) → should pass job posting rule
        lead = _lead(id="b2", business_name="Hiring Solutions Agency")
        passed, filtered = filter_raw_leads([lead], TARGET_LOCATION, [], _settings())
        # One word "hiring" is only 1 signal → passes job posting rule
        reasons = [r for _, r in filtered]
        assert FilterReason.JOB_POSTING not in reasons


# ── Rule 3: Training institute ────────────────────────────────────────────────

class TestTrainingInstitute:

    def test_coaching_centre_filtered(self):
        lead = _lead(id="c1", business_name="Sri Murugan Coaching Centre")
        passed, filtered = filter_raw_leads([lead], TARGET_LOCATION, [], _settings())
        assert any(r == FilterReason.TRAINING_INSTITUTE for _, r in filtered)

    def test_dental_clinic_passes(self):
        """Single word 'clinic' alone should not trigger training filter."""
        lead = _lead(id="c2", business_name="Raj Dental Clinic")
        passed, filtered = filter_raw_leads([lead], TARGET_LOCATION, [], _settings())
        reasons = [r for _, r in filtered]
        assert FilterReason.TRAINING_INSTITUTE not in reasons

    def test_training_center_filtered(self):
        lead = _lead(id="c3", business_name="ABC Training Center Academy")
        passed, filtered = filter_raw_leads([lead], TARGET_LOCATION, [], _settings())
        assert any(r == FilterReason.TRAINING_INSTITUTE for _, r in filtered)

    def test_university_at_start_filtered(self):
        lead = _lead(id="c4", business_name="University of Coimbatore")
        passed, filtered = filter_raw_leads([lead], TARGET_LOCATION, [], _settings())
        assert any(r == FilterReason.TRAINING_INSTITUTE for _, r in filtered)


# ── Rule 4: Franchise listing ─────────────────────────────────────────────────

class TestFranchiseListing:

    def test_franchise_available_filtered(self):
        lead = _lead(
            id="d1",
            business_name="ABC Franchise Available Dealership",
            description="franchise available across India",
        )
        passed, filtered = filter_raw_leads([lead], TARGET_LOCATION, [], _settings())
        assert any(r == FilterReason.FRANCHISE_LISTING for _, r in filtered)


# ── Rule 5: Location mismatch ─────────────────────────────────────────────────

class TestLocationMismatch:

    def test_different_city_filtered(self):
        lead = _lead(id="e1", location="Chennai, Tamil Nadu")
        passed, filtered = filter_raw_leads([lead], "Coimbatore", [], _settings())
        assert any(r == FilterReason.LOCATION_MISMATCH for _, r in filtered)

    def test_same_city_passes(self):
        lead = _lead(id="e2", location="RS Puram, Coimbatore")
        passed, filtered = filter_raw_leads([lead], "Coimbatore", [], _settings())
        reasons = [r for _, r in filtered]
        assert FilterReason.LOCATION_MISMATCH not in reasons

    def test_empty_location_passes(self):
        """Leads with no location data must not be penalised."""
        lead = _lead(id="e3", location="", resolved_location="")
        passed, filtered = filter_raw_leads([lead], "Coimbatore", [], _settings())
        reasons = [r for _, r in filtered]
        assert FilterReason.LOCATION_MISMATCH not in reasons

    def test_null_location_passes(self):
        lead = _lead(id="e4")
        lead["location"] = None
        lead["resolved_location"] = None
        passed, filtered = filter_raw_leads([lead], "Coimbatore", [], _settings())
        reasons = [r for _, r in filtered]
        assert FilterReason.LOCATION_MISMATCH not in reasons


# ── Rule 6: Excluded keywords ─────────────────────────────────────────────────

class TestExcludedKeywords:

    def test_whole_word_match_filtered(self):
        lead = _lead(id="f1", business_name="ABC Digital Marketing Solutions")
        passed, filtered = filter_raw_leads(
            [lead], TARGET_LOCATION, ["digital marketing"], _settings()
        )
        assert any(r == FilterReason.EXCLUDED_KEYWORD for _, r in filtered)

    def test_substring_does_not_match(self):
        """'clinic' must NOT match 'clinicaltesting'."""
        lead = _lead(id="f2", business_name="ClinicalTesting Labs")
        passed, filtered = filter_raw_leads(
            [lead], TARGET_LOCATION, ["clinic"], _settings()
        )
        reasons = [r for _, r in filtered]
        assert FilterReason.EXCLUDED_KEYWORD not in reasons

    def test_empty_excluded_keywords_no_filter(self):
        lead = _lead(id="f3", business_name="ABC Trading Co")
        passed, filtered = filter_raw_leads([lead], TARGET_LOCATION, [], _settings())
        reasons = [r for _, r in filtered]
        assert FilterReason.EXCLUDED_KEYWORD not in reasons


# ── Batch tests ───────────────────────────────────────────────────────────────

class TestBatchFiltering:

    def test_all_valid_leads_pass(self):
        leads = [_lead(id=f"g{i}", business_name=f"Valid Company {i}") for i in range(10)]
        passed, filtered = filter_raw_leads(leads, TARGET_LOCATION, [], _settings())
        assert len(passed) == 10
        assert len(filtered) == 0

    def test_mixed_leads_correct_split(self):
        leads = [
            _lead(id="h1", business_name="Raj Dental Clinic"),              # valid (1 signal, not 2)
            _lead(id="h2", business_name=""),                                 # no name → filtered
            _lead(id="h3", business_name="Sri Murugan Coaching Centre"),      # coaching+centre → filtered
            _lead(id="h4", business_name="Tech Solutions Ltd"),               # valid
            _lead(id="h5", location="Bangalore", business_name="Some Co"),    # location mismatch → filtered
        ]
        passed, filtered = filter_raw_leads(leads, "Coimbatore", [], _settings())
        assert len(passed) == 2
        assert len(filtered) == 3

    def test_first_match_wins_no_double_filter(self):
        """A lead matching two rules should appear only once in filtered list."""
        lead = _lead(id="i1", business_name="")  # no_business_name wins
        _, filtered = filter_raw_leads([lead], TARGET_LOCATION, [], _settings())
        assert len(filtered) == 1
