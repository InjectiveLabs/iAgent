"""
iAgent × x402 Payment Middleware
=================================
Adds x402 pay-per-call support to Injective's iAgent server.

Based on GenTech Labs' production x402 gateway pattern.
Uses the x402 Python SDK v2 for ASGI-compatible payment middleware.

Run:
  pip install x402 python-dotenv
  cp .env.example .env  # fill in your addresses
  python agent_server.py --x402
"""

import os
import re
import logging
from typing import Optional

from dotenv import load_dotenv
from x402.http import FacilitatorConfig, HTTPFacilitatorClient, PaymentOption
from x402.http.types import RouteConfig, RoutesConfig
from x402.http.middleware.fastapi import PaymentMiddlewareASGI
from x402.mechanisms.evm.exact import ExactEvmServerScheme
from x402.schemas import Network
from x402.server import x402ResourceServer
from x402.extensions.bazaar import declare_discovery_extension, OutputConfig

logger = logging.getLogger(__name__)

# ── Compiled Patterns ────────────────────────────────────────────────

_EVM_ADDRESS_RE = re.compile(r"^0x[a-fA-F0-9]{40}$")
_HTTPS_URL_RE = re.compile(r"^https://[a-zA-Z0-9][a-zA-Z0-9.-]+[a-zA-Z0-9](:\d+)?(/.*)?$")

# ── Configuration (loaded from env) ─────────────────────────────────

INJECTIVE_ADDRESS: Optional[str] = None
INJECTIVE_NETWORK: Network = "eip155:1776"  # Injective EVM mainnet
X402_FACILITATOR_URL: Optional[str] = None

# Default pricing
CHAT_PRICE_USD = "0.01"  # $0.01 per chat call
HISTORY_PRICE_USD = "0.005"  # $0.005 per history lookup


def _valid_evm_address(addr: str) -> bool:
    """Validate a 0x-prefixed EVM address (40 hex chars)."""
    return bool(_EVM_ADDRESS_RE.match(addr.strip()))


def _valid_https_url(url: str) -> bool:
    """Validate an HTTPS URL (no file://, no http:// except localhost)."""
    stripped = url.strip()
    if not _HTTPS_URL_RE.match(stripped):
        return False
    return True


def load_x402_config() -> bool:
    """Load x402 configuration from environment. Returns True if configured."""
    load_dotenv()
    global INJECTIVE_ADDRESS, X402_FACILITATOR_URL

    raw_address = os.getenv("X402_PAY_TO_ADDRESS", "")
    raw_facilitator = os.getenv("X402_FACILITATOR_URL", "")

    if not raw_address or not raw_address.strip():
        logger.warning(
            "x402 not configured: X402_PAY_TO_ADDRESS not set. "
            "Set it in .env to enable payment-protected endpoints."
        )
        return False

    if not _valid_evm_address(raw_address):
        logger.error(
            f"Invalid X402_PAY_TO_ADDRESS format: expected 0x-prefixed EVM address "
            f"(40 hex chars), got '{raw_address[:20]}...'"
        )
        return False

    if not raw_facilitator or not raw_facilitator.strip():
        logger.error(
            "x402 not configured: X402_FACILITATOR_URL not set. "
            "Must be set to an HTTPS facilitator URL."
        )
        return False

    if not _valid_https_url(raw_facilitator):
        logger.error(
            f"Invalid X402_FACILITATOR_URL: must be HTTPS URL, "
            f"got '{raw_facilitator[:40]}...'"
        )
        return False

    INJECTIVE_ADDRESS = raw_address.strip()
    X402_FACILITATOR_URL = raw_facilitator.strip()
    return True


def wrap_with_x402(app) -> Optional[PaymentMiddlewareASGI]:
    """Wrap a Quart/ASGI app with x402 payment middleware.

    Returns the middleware instance if configured, None otherwise.
    """
    if not load_x402_config():
        return None

    facilitator = HTTPFacilitatorClient(
        FacilitatorConfig(url=str(X402_FACILITATOR_URL))
    )

    server = x402ResourceServer(facilitator)
    server.register(INJECTIVE_NETWORK, ExactEvmServerScheme())

    routes: RoutesConfig = {
        "POST /chat": RouteConfig(
            accepts=[
                PaymentOption(
                    scheme="exact",
                    pay_to=str(INJECTIVE_ADDRESS),
                    price=f"${CHAT_PRICE_USD}",
                    network=INJECTIVE_NETWORK,
                ),
            ],
            mime_type="application/json",
            description="Chat with Injective AI agent — trading, balances, staking",
            extensions=declare_discovery_extension(
                input={"message": "What is my INJ balance?"},
                input_schema={
                    "type": "object",
                    "properties": {
                        "message": {"type": "string", "description": "User prompt for the agent"}
                    },
                    "required": ["message"],
                },
                body_type="json",
                output=OutputConfig(
                    example={"response": "Your INJ balance is 12.5 INJ", "session_id": "abc123"}
                ),
            ),
        ),
        "GET /history": RouteConfig(
            accepts=[
                PaymentOption(
                    scheme="exact",
                    pay_to=str(INJECTIVE_ADDRESS),
                    price=f"${HISTORY_PRICE_USD}",
                    network=INJECTIVE_NETWORK,
                ),
            ],
            mime_type="application/json",
            description="View chat history for a session",
            extensions=declare_discovery_extension(
                input={"session_id": "abc123"},
                input_schema={
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string", "description": "Session identifier"}
                    },
                    "required": ["session_id"],
                },
                output=OutputConfig(
                    example={"history": [{"role": "user", "content": "hi"}]}
                ),
            ),
        ),
    }

    middleware = PaymentMiddlewareASGI(
        app=app,
        routes=routes,
        server=server,
    )

    logger.info(
        "x402 payment middleware attached: "
        f"POST /chat (${CHAT_PRICE_USD}), "
        f"GET /history (${HISTORY_PRICE_USD})"
    )
    return middleware


# ── Unprotected Discovery Endpoints ──────────────────────────────────

def add_discovery_routes(app) -> None:
    """Add x402 discovery endpoints (no payment required)."""

    @app.route("/pricing")
    async def pricing():
        """List all paid endpoints and their prices."""
        return {
            "gateway": "Injective iAgent × x402",
            "endpoints": [
                {
                    "path": "POST /chat",
                    "price": f"${CHAT_PRICE_USD}",
                    "network": str(INJECTIVE_NETWORK),
                    "description": "Chat with Injective AI agent",
                },
                {
                    "path": "GET /history",
                    "price": f"${HISTORY_PRICE_USD}",
                    "network": str(INJECTIVE_NETWORK),
                    "description": "View chat history",
                },
            ],
        }

    @app.route("/.well-known/x402-bazaar")
    async def bazaar_discovery():
        """Bazaar discovery endpoint for automated agent discovery."""
        return {
            "x402Version": 2,
            "gateway": "Injective iAgent × x402",
            "description": "AI agent for Injective Chain trading, balances, and staking — pay per call via x402",
            "endpoints": [
                {
                    "path": "POST /chat",
                    "description": "Chat with Injective AI agent",
                    "accepts": [
                        {
                            "scheme": "exact",
                            "price": f"${CHAT_PRICE_USD}",
                            "network": str(INJECTIVE_NETWORK),
                            "payTo": INJECTIVE_ADDRESS,
                        }
                    ],
                },
                {
                    "path": "GET /history",
                    "description": "View chat history",
                    "accepts": [
                        {
                            "scheme": "exact",
                            "price": f"${HISTORY_PRICE_USD}",
                            "network": str(INJECTIVE_NETWORK),
                            "payTo": INJECTIVE_ADDRESS,
                        }
                    ],
                },
            ],
            "facilitators": [
                {
                    "name": "x402 Foundation Facilitator",
                    "url": X402_FACILITATOR_URL,
                    "chains": ["eip155:*"],
                },
            ],
        }
