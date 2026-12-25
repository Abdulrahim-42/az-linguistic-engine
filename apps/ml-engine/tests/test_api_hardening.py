"""Tests for AzLingo API-key auth, quota metering, and admin endpoints."""

import sys
from pathlib import Path

import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services import api_key_service


class _FakeCursor:
    def __init__(self, store: dict):
        self.store = store
        self._one = None
        self._all = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql: str, params=()):
        s = " ".join(sql.split()).upper()
        if s.startswith("INSERT INTO API_KEYS"):
            prefix, kh, email, plan, c_lim, a_lim = params
            row = {
                "id": len(self.store["keys"]) + 1,
                "key_prefix": prefix,
                "key_hash": kh,
                "owner_email": email,
                "plan": plan,
                "char_limit": c_lim,
                "chars_used": 0,
                "audio_sec_limit": a_lim,
                "audio_sec_used": 0.0,
                "is_active": True,
                "created_at": "2026-12-25T00:00:00Z",
                "last_used_at": None,
            }
            self.store["keys"].append(row)
            self._one = row
        elif "FROM API_KEYS WHERE KEY_HASH" in s:
            kh = params[0]
            self._one = next((k for k in self.store["keys"] if k["key_hash"] == kh), None)
        elif s.startswith("UPDATE API_KEYS SET CHARS_USED"):
            c, a, kid = params
            for k in self.store["keys"]:
                if k["id"] == kid:
                    k["chars_used"] += c
                    k["audio_sec_used"] += a
        elif s.startswith("UPDATE API_KEYS SET IS_ACTIVE = FALSE"):
            kid = params[0]
            self._one = None
            for k in self.store["keys"]:
                if k["id"] == kid:
                    k["is_active"] = False
                    self._one = {"id": kid}
        elif s.startswith("INSERT INTO API_USAGE_LOGS"):
            self.store["logs"].append(params)
        elif "FROM API_KEYS ORDER BY ID DESC" in s:
            self._all = list(reversed(self.store["keys"]))

    def fetchone(self):
        return self._one

    def fetchall(self):
        return self._all


class _FakeConn:
    def __init__(self, store: dict):
        self.store = store

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def cursor(self):
        return _FakeCursor(self.store)

    def commit(self):
        pass


def test_api_key_lifecycle_and_quotas(monkeypatch):
    store = {"keys": [], "logs": []}
    monkeypatch.setattr(api_key_service, "_get_conn", lambda: _FakeConn(store))
    monkeypatch.setenv("API_KEY_REQUIRED", "true")

    # Missing key -> 401
    with pytest.raises(HTTPException) as exc:
        api_key_service.verify_and_consume(None, endpoint="/tts", chars=10)
    assert exc.value.status_code == 401

    # Create key with 20-char limit
    created = api_key_service.create_api_key("dev@azlingo.az", plan="free", char_limit=20)
    raw = created["api_key"]
    assert raw.startswith("azl_live_")

    # First 15 chars succeed
    row = api_key_service.verify_and_consume(raw, endpoint="/tts", chars=15)
    assert row["owner_email"] == "dev@azlingo.az"

    # Next 10 chars exceed 20-char limit -> 429
    with pytest.raises(HTTPException) as exc2:
        api_key_service.verify_and_consume(raw, endpoint="/tts", chars=10)
    assert exc2.value.status_code == 429

    # Revoke key -> 401
    assert api_key_service.revoke_api_key(created["id"]) is True
    with pytest.raises(HTTPException) as exc3:
        api_key_service.verify_and_consume(raw, endpoint="/tts", chars=1)
    assert exc3.value.status_code == 401
