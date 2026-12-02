import sqlite3
import struct
from datetime import UTC, datetime
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from cryptography import x509
from fastapi import HTTPException

from shelfsight.__main__ import tls_material
from shelfsight.config import ROOT, BusinessConfig, Settings
from shelfsight.providers import (
    DisabledDecisionEngine,
    GeminiVisionModel,
    MediaPipeDetector,
    _thinking_config,
    base64_image,
    decode_image,
)
from shelfsight.security import SupabaseVerifier


def test_supabase_verifier_asks_trusted_auth_service_for_user(monkeypatch):
    calls = []
    response = SimpleNamespace(
        status_code=200, json=lambda: {"id": "a6d5c56b-9c1e-4cf3-92fd-1234567890ab"}
    )

    def fake_get(url, *, headers, timeout):
        calls.append((url, headers, timeout))
        return response

    monkeypatch.setattr("shelfsight.security.httpx.get", fake_get)
    verifier = SupabaseVerifier("https://project.supabase.co/", "sb_publishable_test")
    assert verifier.verify("access-token") == "a6d5c56b-9c1e-4cf3-92fd-1234567890ab"
    assert calls == [
        (
            "https://project.supabase.co/auth/v1/user",
            {"apikey": "sb_publishable_test", "Authorization": "Bearer access-token"},
            5.0,
        )
    ]


def test_supabase_verifier_rejects_invalid_tokens_and_missing_config(monkeypatch):
    from shelfsight.security import SupabaseVerifier

    monkeypatch.setattr(
        "shelfsight.security.httpx.get",
        lambda *a, **kw: SimpleNamespace(status_code=401, json=lambda: {"message": "invalid"}),
    )
    with pytest.raises(HTTPException) as failure:
        SupabaseVerifier("https://project.supabase.co", "sb_publishable_test").verify("bad")
    assert failure.value.status_code == 401
    with pytest.raises(HTTPException) as failure:
        SupabaseVerifier("", "").verify("anything")
    assert failure.value.status_code == 503


def test_supabase_verifier_fails_closed_on_auth_service_unavailability(monkeypatch):
    import httpx

    def fail(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr("shelfsight.security.httpx.get", fail)
    with pytest.raises(HTTPException) as failure:
        SupabaseVerifier("https://project.supabase.co", "sb_publishable_test").verify("token")
    assert failure.value.status_code == 503


def test_image_size_and_encoded_validation():
    config = BusinessConfig(ROOT / "app/assets/defaults.json")
    # Header is enough to reject a decompression bomb before image decoding.
    bomb = b"\x89PNG\r\n\x1a\n" + b"\x00" * 8 + struct.pack(">II", 50000, 50000)
    with pytest.raises(HTTPException) as failure:
        decode_image(bomb, config)
    assert failure.value.status_code == 413
    with pytest.raises(HTTPException):
        base64_image("%%%", config)
    _, encoded = cv2.imencode(".jpg", np.zeros((8, 12, 3), dtype=np.uint8))
    assert decode_image(encoded.tobytes(), config).shape == (8, 12, 3)


def test_providers_fail_closed_without_configuration(tmp_path):
    settings = Settings(
        runtime_dir=tmp_path, model_path=None, gemini_api_key="", gemini_model="", _env_file=None
    )
    config = BusinessConfig(ROOT / "app/assets/defaults.json")
    assert MediaPipeDetector(settings).available is False
    assert GeminiVisionModel(settings, config).available is False
    assert DisabledDecisionEngine().decide("anything", "text", []) is None
    with pytest.raises(HTTPException) as failure:
        GeminiVisionModel(settings, config).scan(b"none")
    assert failure.value.status_code == 503


def test_tls_fingerprint_is_der_digest_and_certificate_is_reused(tmp_path):
    key, cert, fingerprint = tls_material(tmp_path, "192.0.2.42")
    assert key.exists() and cert.exists() and len(fingerprint) == 64
    assert tls_material(tmp_path, "192.0.2.42")[2] == fingerprint
    certificate = x509.load_pem_x509_certificate(cert.read_bytes())
    assert certificate.not_valid_after_utc > datetime.now(UTC)


def test_events_cannot_be_mutated(store):
    client, app, headers, data, detector = store
    event = app.state.db.event("a", data["store"]["id"], "test", {})
    with pytest.raises(sqlite3.IntegrityError):
        app.state.db.execute("UPDATE events SET kind='tampered' WHERE id=?", (event["id"],))


def test_thinking_config_selects_budget_for_gemini_2_5_and_level_for_newer_models():
    assert _thinking_config("gemini-2.5-flash", "") is None
    assert _thinking_config("gemini-3-flash-preview", None) is None

    cfg_25 = _thinking_config("gemini-2.5-flash", "low")
    assert cfg_25 is not None
    assert cfg_25.thinking_budget == 1024
    assert cfg_25.thinking_level is None

    cfg_3 = _thinking_config("gemini-3-flash-preview", "low")
    assert cfg_3 is not None
    assert cfg_3.thinking_budget is None
    assert str(cfg_3.thinking_level).lower().endswith("low")

    cfg_4 = _thinking_config("gemini-4-pro", "high")
    assert cfg_4 is not None
    assert cfg_4.thinking_budget is None
    assert str(cfg_4.thinking_level).lower().endswith("high")


def test_audit_bay_diff_normalizes_minor_arithmetic_slips(tmp_path, monkeypatch):
    import json

    from google import genai

    captured = {}

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            captured["model"] = model
            captured["thinking_config"] = config.thinking_config
            payload = {
                "items": [
                    {
                        "sku_name": "Cola 500ml",
                        "brand": "Acme",
                        "before_facings": 4,
                        "after_facings": 0,
                        "delta": -99,
                        "status": "out_of_shelf",
                    },
                    {
                        "sku_name": "Sparkling Water",
                        "brand": None,
                        "before_facings": 2,
                        "after_facings": 3,
                        "delta": 0,
                        "status": "misplaced",
                    },
                ],
                "out_of_shelf_count": 7,
                "misplaced_count": 4,
                "restock_priority": ["Cola 500ml", "Unaudited SKU", "Cola 500ml"],
                "reasoning_summary": "Cola is out of shelf and Sparkling Water shifted.",
            }
            return SimpleNamespace(text=json.dumps(payload))

    class FakeClient:
        def __init__(self, **kwargs):
            self.models = FakeModels()

        def close(self):
            pass

    monkeypatch.setattr(genai, "Client", FakeClient)
    settings = Settings(
        runtime_dir=tmp_path,
        gemini_api_key="test-key",
        gemini_model="gemini-2.5-flash",
        _env_file=None,
    )
    config = BusinessConfig(ROOT / "app/assets/defaults.json")
    model = GeminiVisionModel(settings, config)
    result = model.audit_bay_diff(b"\xff\xd8before", b"\xff\xd8after", shelf_name="Bay A")

    assert captured["model"] == "gemini-2.5-flash"
    assert captured["thinking_config"].thinking_budget == 1024
    assert result["items"][0]["delta"] == -4
    assert result["items"][1]["delta"] == 1
    assert result["out_of_shelf_count"] == 1
    assert result["misplaced_count"] == 1
    assert result["restock_priority"] == ["Cola 500ml"]
