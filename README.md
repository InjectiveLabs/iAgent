# iAgent × x402 — Pay-Per-Call AI Agent for Injective Chain

Add x402 payment support to Injective's [iAgent](https://github.com/InjectiveLabs/iAgent) — an AI agent fine-tuned on Injective trading.

## What This Does

Wraps iAgent's chat and history endpoints with **x402 pay-per-call middleware**. Agents pay $0.01 per chat call and $0.005 per history lookup — no subscriptions, no API keys, just crypto payments.

## Features

- **x402 v2 payment middleware** — ASGI-compatible, works with Quart/Hypercorn
- **Bazaar discovery** — `/.well-known/x402-bazaar` for automated agent discovery
- **Pricing endpoint** — `GET /pricing` lists all paid endpoints
- **Input validation** — EVM address format + HTTPS URL validation
- **Fail closed** — No default facilitator, must be explicitly configured

## Quick Start

```bash
# Install dependencies
pip install x402 python-dotenv quart hypercorn

# Configure
cp .env.example .env
# Edit .env with your Injective EVM address and facilitator URL

# Run with x402 enabled
python agent_server.py --x402
```

## Configuration

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `X402_PAY_TO_ADDRESS` | Yes | — | Your Injective EVM address (0x...) |
| `X402_FACILITATOR_URL` | Yes | — | x402 facilitator HTTPS URL |
| `OPENAI_API_KEY` | Yes | — | OpenAI API key for iAgent chat |

## Endpoints

| Method | Path | Price | Description |
|--------|------|-------|-------------|
| GET | `/pricing` | Free | List all paid endpoints |
| GET | `/.well-known/x402-bazaar` | Free | x402 discovery metadata |
| POST | `/chat` | $0.01 | Chat with Injective AI agent |
| GET | `/history` | $0.005 | View chat history |
| GET | `/ping` | Free | Health check |

## Testing

```bash
python3 -m pytest tests/ -v
```

## Architecture

```
Agent → x402 Payment → iAgent Server → Injective Chain
         Middleware       (Quart)
              │
              ▼
         x402 Facilitator
         (verifies payment)
```

## License

MIT — see [LICENSE](LICENSE)

## Related

- [Injective iAgent](https://github.com/InjectiveLabs/iAgent) — Original iAgent repo
- [x402 Foundation](https://x402.org) — x402 payment protocol
- [GenTech Labs](https://gentechlabs.net) — Our x402 gateway
