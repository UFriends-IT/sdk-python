from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any, Union


def verify_webhook_signature(
    raw_body: Union[str, bytes],
    signature: str,
    webhook_secret: str,
) -> bool:
    """Validate X-Ufriends-Signature using constant-time HMAC-SHA256."""
    if not raw_body or not signature or not webhook_secret:
        return False
    payload = raw_body.encode("utf-8") if isinstance(raw_body, str) else raw_body
    expected = hmac.new(
        webhook_secret.encode("utf-8"),
        payload,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature.strip())


def verify_and_parse_webhook(
    raw_body: Union[str, bytes],
    signature: str,
    webhook_secret: str,
) -> dict[str, Any]:
    """Verify HMAC-SHA256 signature and return parsed JSON webhook event."""
    if not verify_webhook_signature(raw_body, signature, webhook_secret):
        raise ValueError("Invalid Ufriends webhook signature")
    text = raw_body.decode("utf-8") if isinstance(raw_body, bytes) else raw_body
    return json.loads(text)
