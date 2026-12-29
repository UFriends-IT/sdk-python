# ufriends — Official Python SDK (Sync & Async)

[![Docs](https://img.shields.io/badge/docs-ufriends.com.ng-004687)](https://www.ufriends.com.ng/docs)
[![OpenAPI 3.1](https://img.shields.io/badge/OpenAPI-3.1.0-1E90FF)](https://www.ufriends.com.ng/openapi.json)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](./LICENSE)

Official Python SDK (sync `Ufriends` & async `AsyncUfriends`) covering **all 33 endpoints** of the [Ufriends Developer API v1](https://www.ufriends.com.ng/docs): cheap MTN/Airtel/Glo/9mobile data, airtime, electricity, cable TV, exam PINs, official NIN & BVN verification/slips, manual identity modifications, bulk VTU jobs, virtual accounts, and HMAC-SHA256 webhooks.

## Installation

```bash
pip install ufriends
```

## Quick Start (Sync)

```python
import os
from ufriends import Ufriends

with Ufriends(os.environ["UFRIENDS_API_KEY"]) as client:  # sk_test_... or sk_live_sc_...
    plans = client.services.list("data")
    order = client.services.purchase({
        "serviceId": plans["services"][0]["id"],
        "recipient": "08031234567",
        "amount": plans["services"][0]["price"],
    })
    print(order["reference"], order["status"])
```

## Async Usage (FastAPI / CrewAI / LangGraph)

```python
import os
from ufriends import AsyncUfriends

async def buy_mtn_data():
    async with AsyncUfriends(os.environ["UFRIENDS_API_KEY"]) as client:
        balance = await client.wallet.balance()
        plans = await client.services.list("data")
        return balance, plans
```

## Webhook Verification (Constant-Time HMAC-SHA256)

```python
from ufriends import verify_and_parse_webhook

event = verify_and_parse_webhook(
    raw_body_bytes,
    request.headers["X-Ufriends-Signature"],
    os.environ["UFRIENDS_WEBHOOK_SECRET"],
)
```

## Documentation & MCP Server

- Docs: https://www.ufriends.com.ng/docs
- AI & Coding Agents Guide: https://www.ufriends.com.ng/docs/ai-integration
- Official MCP Server: `npx -y @ufriends/mcp` or `https://www.ufriends.com.ng/mcp`
