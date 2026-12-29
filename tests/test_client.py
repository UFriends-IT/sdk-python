import asyncio
import hashlib
import hmac
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import httpx
from ufriends import (
    AsyncUfriends,
    ScopeError,
    SpendLimitError,
    Ufriends,
    verify_and_parse_webhook,
    verify_webhook_signature,
)


class TestUfriendsPythonSdk(unittest.TestCase):
    def _build_handler(self, calls, retry_state):
        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(
                {
                    "method": request.method,
                    "path": request.url.path,
                    "query": dict(request.url.params),
                    "auth": request.headers.get("authorization"),
                    "content_type": request.headers.get("content-type", ""),
                    "body": request.content.decode("utf-8", errors="ignore"),
                }
            )
            path = request.url.path
            if path == "/api/v1/services/retry-test":
                retry_state["count"] += 1
                if retry_state["count"] == 1:
                    return httpx.Response(
                        429,
                        headers={"Retry-After": "0"},
                        json={"status": 1, "errorCode": 4029, "message": "Rate limited"},
                    )
                return httpx.Response(200, json={"success": True, "services": []})

            if path == "/api/v1/services/spend-cap":
                return httpx.Response(
                    403,
                    json={
                        "status": 1,
                        "errorCode": 4035,
                        "message": "Daily spend limit reached",
                        "dailyLimit": 5000,
                        "dailySpent": 4900,
                        "remaining": 100,
                    },
                )

            if path == "/api/v1/services/scope-err":
                return httpx.Response(
                    403,
                    json={
                        "status": 1,
                        "errorCode": 4034,
                        "requiredScope": "write:vtu",
                        "message": "Missing scope",
                    },
                )

            if path.endswith("/download") and "/slips/" in path:
                return httpx.Response(
                    200,
                    headers={
                        "content-type": "application/pdf",
                        "content-disposition": 'attachment; filename="nin_slip.pdf"',
                    },
                    content=b"%PDF-1.4 sample",
                )

            if path.endswith("/download") and "/bulk/" in path:
                return httpx.Response(
                    200,
                    headers={"content-type": "text/csv; charset=utf-8"},
                    text="phone,status\n08031234567,success\n",
                )

            return httpx.Response(200, json={"ok": True, "path": path})

        return handler

    def test_sync_all_33_endpoints_and_resilience(self):
        calls = []
        retry_state = {"count": 0}
        transport = httpx.MockTransport(self._build_handler(calls, retry_state))

        with Ufriends(
            "sk_test_1234567890abcdef1234567890abcdef",
            retry_base_delay=0.01,
            transport=transport,
        ) as client:
            self.assertTrue(client.is_sandbox)
            client.discovery.info()
            client.services.list("data")
            client.services.verify({"type": "electricity", "customerNumber": "45012345678"})
            client.services.purchase({"serviceId": 10, "recipient": "08031234567", "amount": 500})
            client.identity.pricing()
            client.identity.verify_bvn({"bvn": "22222222222"})
            client.identity.verify_nin({"nin": "11111111111", "slipType": "premium"})
            client.identity.list_reports("nin", page=1, limit=10)
            client.identity.get_report("nin", 12)
            pdf = client.identity.download_slip("nin", 12)
            self.assertEqual(pdf.data, b"%PDF-1.4 sample")
            self.assertEqual(pdf.filename, "nin_slip.pdf")
            pdf2 = client.identity.download_slip_by_ref("REF-1")
            self.assertEqual(pdf2.content_type, "application/pdf")
            client.manual_services.pricing()
            client.manual_services.upload_id(b"img-bytes", "id.jpg", "image/jpeg")
            client.manual_services.submit({"serviceType": "nin_modification", "details": {"reason": "fix"}})
            client.manual_services.history(page=1)
            client.manual_services.get(9)
            client.manual_services.get_proof(9)
            client.pins.available(5)
            client.pins.purchase({"serviceId": 5, "quantity": 1})
            client.pins.purchase_recharge_cards({"network": "MTN", "denomination": 100, "quantity": 2})
            client.wallet.balance()
            client.wallet.transactions(page=1)
            client.wallet.get_transaction("TXN-1")
            client.wallet.list_virtual_accounts()
            client.wallet.create_virtual_account("PAYMENTPOINT")
            client.bulk.create_job([{"service": "airtime", "phone": "08031234567", "amount": 100}])
            client.bulk.create_job_from_csv("service,phone,amount\nairtime,08031234567,100\n")
            client.bulk.get_job_status(44)
            csv_text = client.bulk.download_results(44)
            self.assertIn("08031234567,success", csv_text)
            client.webhooks.configure("https://example.com/wh")
            client.webhooks.get_config()
            client.webhooks.test()
            client.webhooks.regenerate_secret()
            client.webhooks.logs(10)

            self.assertEqual(len(calls), 34)
            self.assertIsNone(calls[0]["auth"])
            purchase_body = json.loads(calls[3]["body"])
            self.assertEqual(len(purchase_body["idempotencyKey"]), 36)
            self.assertIn("multipart/form-data", calls[12]["content_type"])

            res = client.services.list("retry-test")
            self.assertTrue(res["success"])
            self.assertEqual(retry_state["count"], 2)

            with self.assertRaises(SpendLimitError) as ctx:
                client.services.list("spend-cap")
            self.assertEqual(ctx.exception.error_code, 4035)
            self.assertEqual(ctx.exception.remaining, 100)

            with self.assertRaises(ScopeError) as ctx2:
                client.services.list("scope-err")
            self.assertEqual(ctx2.exception.required_scope, "write:vtu")

    def test_async_client_and_webhooks(self):
        calls = []
        retry_state = {"count": 0}
        transport = httpx.MockTransport(self._build_handler(calls, retry_state))

        async def run():
            async with AsyncUfriends(
                "sk_test_1234567890abcdef1234567890abcdef",
                retry_base_delay=0.01,
                transport=transport,
            ) as client:
                bal = await client.wallet.balance()
                self.assertTrue(bal["ok"])
                res = await client.services.list("retry-test")
                self.assertTrue(res["success"])

        asyncio.run(run())

        secret = "whsec_python_test"
        raw = json.dumps({"event": "transaction.success", "data": {"reference": "TXN-PY"}})
        sig = hmac.new(secret.encode(), raw.encode(), hashlib.sha256).hexdigest()
        self.assertTrue(verify_webhook_signature(raw, sig, secret))
        self.assertFalse(verify_webhook_signature(raw, "bad", secret))
        parsed = verify_and_parse_webhook(raw, sig, secret)
        self.assertEqual(parsed["event"], "transaction.success")


if __name__ == "__main__":
    unittest.main()
