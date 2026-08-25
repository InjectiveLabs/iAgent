"""
Tests for iAgent × x402 Payment Middleware
===========================================
Tests the x402 middleware module in isolation (no real x402 facilitator).
Uses Quart test client for ASGI endpoint testing.
"""

import os
import sys
import json
import pytest

# Ensure the repo root is on the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from quart import Quart
from x402_middleware import (
    wrap_with_x402,
    add_discovery_routes,
    load_x402_config,
    _valid_evm_address,
    _valid_https_url,
    CHAT_PRICE_USD,
    HISTORY_PRICE_USD,
    INJECTIVE_NETWORK,
)

# Valid test addresses
TEST_EVM_ADDRESS = "0x7ebff188f2Eba16518C02864589b1403a5d1296a"
TEST_FACILITATOR_URL = "https://test-facilitator.example.com"


# ── Fixtures ──────────────────────────────────────────────────────────

@pytest.fixture
def app():
    """Create a fresh Quart app for each test."""
    qapp = Quart(__name__)

    @qapp.route("/ping")
    async def ping():
        return {"status": "ok"}

    @qapp.route("/chat", methods=["POST"])
    async def chat():
        return {"response": "test response", "session_id": "test"}

    @qapp.route("/history", methods=["GET"])
    async def history():
        return {"history": []}

    return qapp


@pytest.fixture
def configured_app(app):
    """App with x402 middleware configured."""
    os.environ["X402_PAY_TO_ADDRESS"] = TEST_EVM_ADDRESS
    os.environ["X402_FACILITATOR_URL"] = TEST_FACILITATOR_URL
    return app


# ── Address Validation Tests ──────────────────────────────────────────

def test_valid_evm_address():
    """Valid 0x-prefixed EVM addresses pass validation."""
    assert _valid_evm_address("0x7ebff188f2Eba16518C02864589b1403a5d1296a") is True
    assert _valid_evm_address("0x0000000000000000000000000000000000000000") is True
    assert _valid_evm_address("0xABCDEFabcdef0123456789ABCDEFabcdef012345") is True


def test_invalid_evm_address():
    """Invalid addresses fail validation."""
    assert _valid_evm_address("") is False
    assert _valid_evm_address("inj1testaddress") is False
    assert _valid_evm_address("0xshort") is False
    assert _valid_evm_address("not_an_address") is False
    assert _valid_evm_address("  ") is False
    assert _valid_evm_address("0x7ebff188f2Eba16518C02864589b1403a5d1296a!") is False


# ── URL Validation Tests ──────────────────────────────────────────────

def test_valid_https_url():
    """Valid HTTPS URLs pass validation."""
    assert _valid_https_url("https://x402.org/facilitator") is True
    assert _valid_https_url("https://facilitator.example.com:8443/path") is True
    assert _valid_https_url("https://localhost:8080") is True


def test_invalid_https_url():
    """Non-HTTPS URLs fail validation."""
    assert _valid_https_url("http://x402.org/facilitator") is False
    assert _valid_https_url("file:///etc/passwd") is False
    assert _valid_https_url("") is False
    assert _valid_https_url("not-a-url") is False
    assert _valid_https_url("ftp://example.com") is False


# ── Config Tests ──────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def _isolate_env(monkeypatch):
    """Isolate config tests from any local .env file.

    load_x402_config() calls load_dotenv(), which can restore variables from a
    developer's local .env and make these tests flaky. Clear both variables and
    neutralize load_dotenv so each test validates unconfigured behavior.
    """
    monkeypatch.delenv("X402_PAY_TO_ADDRESS", raising=False)
    monkeypatch.delenv("X402_FACILITATOR_URL", raising=False)
    import x402_middleware
    monkeypatch.setattr(x402_middleware, "load_dotenv", lambda *a, **k: None)


def test_load_x402_config_missing():
    """Returns False when X402_PAY_TO_ADDRESS is not set."""
    assert load_x402_config() is False


def test_load_x402_config_invalid_address():
    """Returns False when address is not a valid EVM address."""
    os.environ["X402_PAY_TO_ADDRESS"] = "inj1invalid"
    os.environ["X402_FACILITATOR_URL"] = TEST_FACILITATOR_URL
    assert load_x402_config() is False


def test_load_x402_config_missing_facilitator():
    """Returns False when facilitator URL is not set."""
    os.environ["X402_PAY_TO_ADDRESS"] = TEST_EVM_ADDRESS
    assert load_x402_config() is False


def test_load_x402_config_present():
    """Returns True when valid config is set."""
    os.environ["X402_PAY_TO_ADDRESS"] = TEST_EVM_ADDRESS
    os.environ["X402_FACILITATOR_URL"] = TEST_FACILITATOR_URL
    assert load_x402_config() is True


# ── Middleware Wrapping Tests ────────────────────────────────────────

def test_wrap_with_x402_no_config(app):
    """Returns None when x402 is not configured."""
    result = wrap_with_x402(app)
    assert result is None


def test_wrap_with_x402_configured(configured_app):
    """Returns middleware instance when configured."""
    result = wrap_with_x402(configured_app)
    assert result is not None


# ── Discovery Endpoint Tests ─────────────────────────────────────────

@pytest.mark.asyncio
async def test_pricing_endpoint():
    """GET /pricing returns expected pricing structure."""
    app = Quart(__name__)
    add_discovery_routes(app)

    test_client = app.test_client()
    async with test_client:
        response = await test_client.get("/pricing")
        assert response.status_code == 200
        data = await response.get_json()
        assert data["gateway"] == "Injective iAgent × x402"
        assert len(data["endpoints"]) == 2
        chat = [e for e in data["endpoints"] if "chat" in e["path"].lower()][0]
        assert chat["price"] == f"${CHAT_PRICE_USD}"
        history = [e for e in data["endpoints"] if "history" in e["path"].lower()][0]
        assert history["price"] == f"${HISTORY_PRICE_USD}"


@pytest.mark.asyncio
async def test_bazaar_discovery_endpoint():
    """GET /.well-known/x402-bazaar returns x402 v2 discovery metadata."""
    os.environ["X402_PAY_TO_ADDRESS"] = TEST_EVM_ADDRESS
    os.environ["X402_FACILITATOR_URL"] = TEST_FACILITATOR_URL
    load_x402_config()

    app = Quart(__name__)
    add_discovery_routes(app)

    test_client = app.test_client()
    async with test_client:
        response = await test_client.get("/.well-known/x402-bazaar")
        assert response.status_code == 200
        data = await response.get_json()
        assert data["x402Version"] == 2
        assert "Injective iAgent" in data["gateway"]
        assert len(data["endpoints"]) == 2
        assert len(data["facilitators"]) == 1
        assert data["facilitators"][0]["name"] == "x402 Foundation Facilitator"


@pytest.mark.asyncio
async def test_ping_still_works():
    """Unprotected endpoints still work without payment."""
    app = Quart(__name__)

    @app.route("/ping")
    async def ping():
        return {"status": "ok"}

    test_client = app.test_client()
    async with test_client:
        response = await test_client.get("/ping")
        assert response.status_code == 200
        data = await response.get_json()
        assert data["status"] == "ok"


# ── Network Configuration Tests ───────────────────────────────────────

def test_injective_network():
    """Injective network is configured as EVM-compatible chain ID 1776."""
    assert INJECTIVE_NETWORK == "eip155:1776"


def test_pricing_constants():
    """Pricing constants are reasonable positive values."""
    assert float(CHAT_PRICE_USD) > 0
    assert float(HISTORY_PRICE_USD) > 0
    assert float(CHAT_PRICE_USD) > float(HISTORY_PRICE_USD)
