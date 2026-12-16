"""Tests for the database-backed configuration store.

Settings, integrations, API keys, and policies used to live in JSON files, which
silently reset on any deploy with an ephemeral filesystem. These tests pin the
database behaviour, including the idempotent first-run seeding.
"""

import os

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("GATEWAY_API_KEY", "test-admin-key")

from app.services import config_store  # noqa: E402


@pytest.fixture()
def session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as db:
        config_store.seed_defaults(db)
        yield db


def test_seeding_matches_the_previous_file_defaults(session):
    settings = config_store.get_settings(session)
    assert settings["org_name"] == "Guardians AI Production"
    assert settings["retention_days"] == "90"
    # Alerting is opt-in: a fresh install must not POST to a placeholder URL.
    assert settings["webhook_url"] == ""

    integrations = config_store.list_integrations(session)
    assert [item["id"] for item in integrations] == [
        "shopify",
        "gmail",
        "whatsapp",
        "webhook",
    ]
    assert integrations[3]["active"] is False

    policies = config_store.get_policies(session)
    assert policies["financial_threshold"] == 5000.0


def test_seeding_is_idempotent(session):
    config_store.seed_defaults(session)

    assert len(config_store.list_integrations(session)) == 4


def test_settings_round_trip(session):
    updated = config_store.save_settings(
        session,
        {
            "org_name": "Acme Ops",
            "cluster_region": "eu-west-1",
            "webhook_url": "https://hooks.slack.com/services/AAA",
            "retention_days": "30",
        },
    )

    assert updated["org_name"] == "Acme Ops"
    assert config_store.get_settings(session)["retention_days"] == "30"


def test_api_key_secret_is_returned_once_and_only_the_hash_is_stored(session):
    created = config_store.create_api_key(session, "CI agent")

    assert created["secret_key"].startswith("gkey_live_")
    assert "..." in created["key_prefix"]
    assert created["secret_key"] not in str(config_store.list_api_keys(session))

    stored = config_store.verify_api_key_hash(session, created["secret_key"])
    assert stored is not None
    assert stored.key_hash == config_store.hash_key(created["secret_key"])


def test_unknown_or_revoked_keys_do_not_verify(session):
    created = config_store.create_api_key(session, "short-lived")

    assert config_store.verify_api_key_hash(session, "gkey_live_nope") is None
    assert config_store.revoke_api_key(session, created["id"]) is True
    assert config_store.verify_api_key_hash(session, created["secret_key"]) is None
    assert config_store.revoke_api_key(session, created["id"]) is False


def test_keys_carry_scopes_and_an_optional_expiry(session):
    created = config_store.create_api_key(
        session, "scoped agent", scopes=["intercept"], expires_in_days=30
    )

    assert created["scopes"] == ["intercept"]
    assert created["expires_at"] is not None
    assert created["status"] == "active"
    assert config_store.verify_api_key_hash(session, created["secret_key"]) is not None


def test_unknown_scope_is_rejected(session):
    with pytest.raises(ValueError, match="Unknown scopes"):
        config_store.create_api_key(session, "bad", scopes=["admin"])


def test_expired_keys_do_not_verify(session):
    from datetime import datetime, timedelta, timezone

    created = config_store.create_api_key(session, "expiring", expires_in_days=1)
    stored = config_store.verify_api_key_hash(session, created["secret_key"])
    stored.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    session.add(stored)
    session.commit()

    assert config_store.verify_api_key_hash(session, created["secret_key"]) is None
    assert config_store.list_api_keys(session)[0]["status"] == "expired"


def test_keys_can_be_disabled_and_reenabled(session):
    created = config_store.create_api_key(session, "toggle")

    disabled = config_store.set_api_key_enabled(session, created["id"], False)
    assert disabled["enabled"] is False
    assert disabled["status"] == "disabled"
    assert config_store.verify_api_key_hash(session, created["secret_key"]) is None

    enabled = config_store.set_api_key_enabled(session, created["id"], True)
    assert enabled["status"] == "active"
    assert config_store.verify_api_key_hash(session, created["secret_key"]) is not None


def test_revocation_is_soft_and_keeps_the_row(session):
    created = config_store.create_api_key(session, "revoked")

    assert config_store.revoke_api_key(session, created["id"]) is True
    listed = config_store.list_api_keys(session)
    assert listed[0]["status"] == "revoked"
    assert listed[0]["revoked_at"] is not None


def test_key_usage_timestamp_is_recorded(session):
    created = config_store.create_api_key(session, "agent")
    stored = config_store.verify_api_key_hash(session, created["secret_key"])

    config_store.touch_api_key(session, stored)

    assert "UTC" in stored.last_used


def test_key_usage_is_only_written_once_per_minute(session, monkeypatch):
    from datetime import datetime, timezone

    created = config_store.create_api_key(session, "agent")
    stored = config_store.verify_api_key_hash(session, created["secret_key"])
    commits = {"count": 0}
    real_commit = session.commit

    def counting_commit():
        commits["count"] += 1
        return real_commit()

    monkeypatch.setattr(session, "commit", counting_commit)
    moment = datetime(2026, 1, 1, 12, 0, 30, tzinfo=timezone.utc)

    config_store.touch_api_key(session, stored, now=moment)
    first = stored.last_used
    config_store.touch_api_key(session, stored, now=moment)

    assert stored.last_used == first
    assert commits["count"] == 1


def test_integrations_upsert_and_toggle(session):
    saved = config_store.upsert_integration(
        session,
        {
            "id": "linear",
            "name": "Linear",
            "type": "Issue Tracker",
            "active": True,
            "endpoint": "http://127.0.0.1:8000/v1/intercept/",
        },
    )
    assert saved["id"] == "linear"

    toggled = config_store.toggle_integration(session, "linear")
    assert toggled["active"] is False

    # Saving the same ID again replaces the record instead of duplicating it.
    config_store.upsert_integration(session, {**saved, "name": "Linear (prod)"})
    listed = config_store.list_integrations(session)
    assert [item["id"] for item in listed].count("linear") == 1
    assert listed[0]["name"] == "Linear (prod)"

    assert config_store.toggle_integration(session, "missing") is None


def test_forward_url_round_trips_and_survives_unrelated_saves(session):
    saved = config_store.upsert_integration(
        session,
        {
            "id": "erp",
            "name": "ERP",
            "type": "Back Office",
            "active": True,
            "endpoint": "https://erp.example.com/intercept",
            "forward_url": "https://erp.example.com/execute",
        },
    )
    assert saved["forward_url"] == "https://erp.example.com/execute"

    # The console saves connectors without the field; that must not clear it.
    config_store.upsert_integration(
        session,
        {
            "id": "erp",
            "name": "ERP (renamed)",
            "type": "Back Office",
            "active": True,
            "endpoint": "https://erp.example.com/intercept",
        },
    )

    assert config_store.get_integration(session, "erp")["forward_url"] == (
        "https://erp.example.com/execute"
    )
    assert config_store.get_integration(session, "missing") is None


def test_cached_policies_avoid_repeated_reads(session, monkeypatch):
    config_store.invalidate_policy_cache()
    calls = {"count": 0}
    real = config_store.get_policies

    def counting(session_):
        calls["count"] += 1
        return real(session_)

    monkeypatch.setattr(config_store, "get_policies", counting)

    first = config_store.get_policies_cached(session)
    second = config_store.get_policies_cached(session)

    assert calls["count"] == 1
    assert first == second
    assert first["financial_threshold"] == 5000.0


def test_saving_policies_invalidates_the_cache(session):
    config_store.invalidate_policy_cache()
    assert config_store.get_policies_cached(session)["financial_threshold"] == 5000.0

    config_store.save_policies(session, {"financial_threshold": 250.0})

    assert config_store.get_policies_cached(session)["financial_threshold"] == 250.0


def test_cached_policies_expire_after_the_ttl(session):
    config_store.invalidate_policy_cache()
    config_store.get_policies_cached(session, ttl=0.0)

    assert config_store.get_policies_cached(session, ttl=0.0)["financial_threshold"] == 5000.0


def test_policy_threshold_must_be_non_negative_and_finite(session):
    import math

    with pytest.raises(ValueError, match="financial_threshold"):
        config_store.save_policies(session, {"financial_threshold": -1})
    with pytest.raises(ValueError, match="financial_threshold"):
        config_store.save_policies(session, {"financial_threshold": math.nan})
    with pytest.raises(ValueError, match="financial_threshold"):
        config_store.save_policies(session, {"financial_threshold": math.inf})

    assert config_store.get_policies(session)["financial_threshold"] == 5000.0


def test_settings_reject_non_http_webhook_urls():
    from app.api.v1.settings import SettingsUpdateRequest
    from pydantic import ValidationError

    base = {
        "org_name": "Acme",
        "cluster_region": "eu-west-1",
        "retention_days": "90",
    }

    for bad_url in ("ftp://hooks.example.com/x", "not a url", "javascript:alert(1)"):
        with pytest.raises(ValidationError):
            SettingsUpdateRequest(**base, webhook_url=bad_url)

    assert SettingsUpdateRequest(**base, webhook_url="").webhook_url == ""
    cleaned = SettingsUpdateRequest(
        **base, webhook_url="  https://hooks.slack.com/services/AAA  "
    )
    assert cleaned.webhook_url == "https://hooks.slack.com/services/AAA"


def test_policies_are_persisted_and_applied_to_the_rule_engine(session):
    from app.services.rule_engine import RuleEngine

    engine = RuleEngine()
    updated = config_store.save_policies(
        session,
        {
            "prompt_injection_guard": False,
            "destructive_blocker": False,
            "financial_threshold": 250.0,
            "pii_sanitization": False,
        },
    )

    assert updated["financial_threshold"] == 250.0
    assert config_store.get_policies(session)["prompt_injection_guard"] is False

    engine.apply_policies(updated)
    assert engine.prompt_injection_guard is False
    assert engine.max_financial_threshold == 250.0
