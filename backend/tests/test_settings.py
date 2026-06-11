"""
Tests for backend/config/settings.py.

Verifies that:
  - Missing required fields raise a clear ValidationError at startup
  - Optional fields have the correct safe defaults
  - The REDIS_URL default is correct
  - GOOGLE_PLACES_API_KEY and TAVILY_API_KEY are optional (required Phase 4+)
  - SUPABASE_JWT_SECRET is required (Phase 3+)
"""

import os
import pytest
from pydantic import ValidationError


def _clear_settings_cache():
    """Clear the LRU cache so each test gets a fresh Settings instance."""
    from config.settings import get_settings
    get_settings.cache_clear()


class TestRequiredFields:
    """Settings must raise ValidationError when required fields are missing."""

    def test_missing_supabase_url_raises(self, monkeypatch):
        """Removing SUPABASE_URL must raise ValidationError."""
        _clear_settings_cache()

        # Set all required vars except SUPABASE_URL
        monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-service-key")
        monkeypatch.setenv("SUPABASE_ANON_KEY", "test-anon-key")
        monkeypatch.setenv("SUPABASE_JWT_SECRET", "test-jwt-secret")
        monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "test-google-key")
        monkeypatch.setenv("TAVILY_API_KEY", "test-tavily-key")
        monkeypatch.delenv("SUPABASE_URL", raising=False)

        from config.settings import Settings

        with pytest.raises(ValidationError) as exc_info:
            Settings(_env_file=None)  # Skip .env file in test

        errors = exc_info.value.errors()
        field_names = [e["loc"][0] for e in errors]
        assert "SUPABASE_URL" in field_names, (
            f"Expected 'SUPABASE_URL' in ValidationError fields, got: {field_names}"
        )

    def test_missing_supabase_service_role_key_raises(self, monkeypatch):
        """Removing SUPABASE_SERVICE_ROLE_KEY must raise ValidationError."""
        _clear_settings_cache()

        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.setenv("SUPABASE_ANON_KEY", "test-anon-key")
        monkeypatch.setenv("SUPABASE_JWT_SECRET", "test-jwt-secret")
        monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "test-google-key")
        monkeypatch.setenv("TAVILY_API_KEY", "test-tavily-key")
        monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)

        from config.settings import Settings

        with pytest.raises(ValidationError) as exc_info:
            Settings(_env_file=None)

        errors = exc_info.value.errors()
        field_names = [e["loc"][0] for e in errors]
        assert "SUPABASE_SERVICE_ROLE_KEY" in field_names

    def test_missing_anon_key_raises(self, monkeypatch):
        """Removing SUPABASE_ANON_KEY must raise ValidationError."""
        _clear_settings_cache()

        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-service-key")
        monkeypatch.setenv("SUPABASE_JWT_SECRET", "test-jwt-secret")
        monkeypatch.delenv("SUPABASE_ANON_KEY", raising=False)

        from config.settings import Settings

        with pytest.raises(ValidationError) as exc_info:
            Settings(_env_file=None)

        errors = exc_info.value.errors()
        field_names = [e["loc"][0] for e in errors]
        assert "SUPABASE_ANON_KEY" in field_names

    def test_missing_jwt_secret_raises(self, monkeypatch):
        """Removing SUPABASE_JWT_SECRET must raise ValidationError (Phase 3+)."""
        _clear_settings_cache()

        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-service-key")
        monkeypatch.setenv("SUPABASE_ANON_KEY", "test-anon-key")
        monkeypatch.delenv("SUPABASE_JWT_SECRET", raising=False)

        from config.settings import Settings

        with pytest.raises(ValidationError) as exc_info:
            Settings(_env_file=None)

        errors = exc_info.value.errors()
        field_names = [e["loc"][0] for e in errors]
        assert "SUPABASE_JWT_SECRET" in field_names


class TestDefaults:
    """Optional settings must have correct safe defaults."""

    def _make_settings(self, monkeypatch):
        """Create a Settings instance with all required fields provided."""
        _clear_settings_cache()
        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-service-key")
        monkeypatch.setenv("SUPABASE_ANON_KEY", "test-anon-key")
        monkeypatch.setenv("SUPABASE_JWT_SECRET", "test-jwt-secret")
        monkeypatch.setenv("GOOGLE_PLACES_API_KEY", "test-google-key")
        monkeypatch.setenv("TAVILY_API_KEY", "test-tavily-key")
        # Remove optional vars to test defaults
        monkeypatch.delenv("REDIS_URL", raising=False)
        monkeypatch.delenv("ENVIRONMENT", raising=False)
        monkeypatch.delenv("DEBUG", raising=False)
        monkeypatch.delenv("AI_PROVIDER", raising=False)

        from config.settings import Settings
        return Settings(_env_file=None)

    def test_redis_url_defaults_to_localhost(self, monkeypatch):
        """REDIS_URL must default to redis://localhost:6379."""
        settings = self._make_settings(monkeypatch)
        assert settings.REDIS_URL == "redis://localhost:6379"

    def test_environment_defaults_to_development(self, monkeypatch):
        """ENVIRONMENT must default to 'development'."""
        settings = self._make_settings(monkeypatch)
        assert settings.ENVIRONMENT == "development"

    def test_debug_defaults_to_true(self, monkeypatch):
        """DEBUG must default to True."""
        settings = self._make_settings(monkeypatch)
        assert settings.DEBUG is True

    def test_ai_provider_defaults_to_ollama(self, monkeypatch):
        """AI_PROVIDER must default to 'ollama'."""
        settings = self._make_settings(monkeypatch)
        assert settings.AI_PROVIDER == "ollama"

    def test_optional_api_keys_default_to_empty_string(self, monkeypatch):
        """GOOGLE_PLACES_API_KEY and TAVILY_API_KEY are optional — default to ''."""
        _clear_settings_cache()
        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-service-key")
        monkeypatch.setenv("SUPABASE_ANON_KEY", "test-anon-key")
        monkeypatch.setenv("SUPABASE_JWT_SECRET", "test-jwt-secret")
        monkeypatch.delenv("GOOGLE_PLACES_API_KEY", raising=False)
        monkeypatch.delenv("TAVILY_API_KEY", raising=False)

        from config.settings import Settings
        settings = Settings(_env_file=None)

        assert settings.GOOGLE_PLACES_API_KEY == ""
        assert settings.TAVILY_API_KEY == ""
