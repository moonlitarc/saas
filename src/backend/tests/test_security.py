"""
Unit tests for core/security.py.
Tests password hashing, JWT tokens, and Vapi webhook validation.
"""
import time
from datetime import timedelta

import jwt
import pytest

from core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    validate_vapi_secret,
    verify_password,
)


class TestPasswordHashing:
    def test_hash_and_verify_correct(self):
        password = "SecurePass123!"
        hashed = hash_password(password)
        assert hashed != password
        assert verify_password(password, hashed) is True

    def test_verify_wrong_password(self):
        hashed = hash_password("correct_password")
        assert verify_password("wrong_password", hashed) is False

    def test_hash_produces_unique_values(self):
        password = "SamePassword"
        hash1 = hash_password(password)
        hash2 = hash_password(password)
        assert hash1 != hash2  # bcrypt uses random salt

    def test_hash_empty_string(self):
        hashed = hash_password("")
        assert verify_password("", hashed) is True
        assert verify_password("notempty", hashed) is False


class TestAccessToken:
    def test_create_and_decode(self):
        data = {"sub": "user-123", "email": "test@test.com", "role": "admin"}
        token = create_access_token(data)
        payload = decode_token(token)

        assert payload["sub"] == "user-123"
        assert payload["email"] == "test@test.com"
        assert payload["role"] == "admin"
        assert payload["type"] == "access"
        assert "exp" in payload

    def test_custom_expiry(self):
        token = create_access_token(
            {"sub": "user-1"},
            expires_delta=timedelta(minutes=5),
        )
        payload = decode_token(token)
        assert payload["sub"] == "user-1"

    def test_expired_token_raises(self):
        token = create_access_token(
            {"sub": "user-1"},
            expires_delta=timedelta(seconds=-1),
        )
        with pytest.raises(jwt.ExpiredSignatureError):
            decode_token(token)

    def test_tampered_token_raises(self):
        token = create_access_token({"sub": "user-1"})
        tampered = token[:-5] + "XXXXX"
        with pytest.raises(jwt.InvalidTokenError):
            decode_token(tampered)


class TestRefreshToken:
    def test_create_and_decode(self):
        token = create_refresh_token("user-456")
        payload = decode_token(token)

        assert payload["sub"] == "user-456"
        assert payload["type"] == "refresh"
        assert "exp" in payload

    def test_refresh_token_not_access(self):
        token = create_refresh_token("user-1")
        payload = decode_token(token)
        assert payload["type"] != "access"


class TestVapiSecret:
    def test_valid_secret(self, monkeypatch):
        import core.security
        monkeypatch.setattr(core.security.settings, "VAPI_SERVER_SECRET", "test-vapi-secret")
        assert validate_vapi_secret("test-vapi-secret") is True

    def test_invalid_secret(self, monkeypatch):
        import core.security
        monkeypatch.setattr(core.security.settings, "VAPI_SERVER_SECRET", "test-vapi-secret")
        assert validate_vapi_secret("wrong-secret") is False

    def test_empty_secret_fails(self, monkeypatch):
        import core.security
        monkeypatch.setattr(core.security.settings, "VAPI_SERVER_SECRET", "")
        monkeypatch.setenv("VAPI_SERVER_SECRET", "")
        from core.config import get_settings
        get_settings.cache_clear()
        assert validate_vapi_secret("any-value") is False
