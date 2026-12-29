from __future__ import annotations

import asyncio
import re
import time
import uuid
from dataclasses import dataclass
from typing import Any, Optional, Union
from urllib.parse import quote

import httpx

from .errors import UfriendsApiError, build_api_error

DEFAULT_BASE_URL = "https://www.ufriends.com.ng/api/v1"
RETRYABLE_STATUSES = {429, 502, 503, 504}


@dataclass
class BinaryDownload:
    data: bytes
    content_type: str
    filename: Optional[str] = None


def _parse_filename(content_disposition: Optional[str]) -> Optional[str]:
    if not content_disposition:
        return None
    m = re.search(r'filename\*?=(?:UTF-8\'\'|")?([^";]+)', content_disposition, re.I)
    return m.group(1).rstrip('"').strip() if m else None


def _ensure_idempotency(payload: dict[str, Any]) -> dict[str, Any]:
    out = dict(payload)
    if not out.get("idempotencyKey"):
        out["idempotencyKey"] = str(uuid.uuid4())
    return out


def _clean_params(params: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    if not params:
        return None
    cleaned = {k: v for k, v in params.items() if v is not None and str(v) != ""}
    return cleaned or None


def _decode_response(response: httpx.Response, response_type: str) -> Any:
    if response.status_code >= 400:
        try:
            payload = response.json()
        except Exception:
            payload = {"message": response.text or f"HTTP {response.status_code}"}
        msg = (
            payload.get("message")
            or payload.get("error")
            or f"Ufriends API error (HTTP {response.status_code})"
            if isinstance(payload, dict)
            else f"Ufriends API error (HTTP {response.status_code})"
        )
        raise build_api_error(str(msg), response.status_code, payload)

    if response_type == "binary":
        return BinaryDownload(
            data=response.content,
            content_type=response.headers.get("content-type", "application/octet-stream"),
            filename=_parse_filename(response.headers.get("content-disposition")),
        )
    if response_type == "text":
        return response.text
    return response.json()


class _SyncResourcesMixin:
    def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: Optional[dict[str, Any]] = None,
        params: Optional[dict[str, Any]] = None,
        files: Any = None,
        auth: bool = True,
        response_type: str = "json",
        idempotent: bool = False,
    ) -> Any:
        raise NotImplementedError


class _ResourceBase:
    def __init__(self, client: Any) -> None:
        self._client = client


class DiscoveryResource(_ResourceBase):
    def info(self) -> Any:
        return self._client._request("GET", "", auth=False)


class ServicesResource(_ResourceBase):
    def list(self, service_type: str) -> Any:
        return self._client._request("GET", f"/services/{quote(service_type, safe='')}")

    def verify(self, params: dict[str, Any]) -> Any:
        return self._client._request("POST", "/services/verify", json_body=params)

    def purchase(self, params: dict[str, Any]) -> Any:
        return self._client._request(
            "POST", "/services/purchase", json_body=_ensure_idempotency(params), idempotent=True
        )


class IdentityResource(_ResourceBase):
    def pricing(self) -> Any:
        return self._client._request("GET", "/identity/pricing")

    def verify_bvn(self, params: dict[str, Any]) -> Any:
        return self._client._request(
            "POST", "/identity/bvn", json_body=_ensure_idempotency(params), idempotent=True
        )

    def verify_nin(self, params: dict[str, Any]) -> Any:
        return self._client._request(
            "POST", "/identity/nin", json_body=_ensure_idempotency(params), idempotent=True
        )

    def list_reports(self, report_type: str = "nin", **query: Any) -> Any:
        return self._client._request("GET", "/identity/reports", params={"type": report_type, **query})

    def get_report(self, report_type: str, report_id: Union[int, str]) -> Any:
        return self._client._request(
            "GET",
            f"/identity/reports/{quote(report_type, safe='')}/{quote(str(report_id), safe='')}",
        )

    def download_slip(self, report_type: str, report_id: Union[int, str]) -> Any:
        return self._client._request(
            "GET",
            f"/identity/slips/{quote(report_type, safe='')}/{quote(str(report_id), safe='')}/download",
            response_type="binary",
        )

    def download_slip_by_ref(self, reference: str) -> Any:
        return self._client._request(
            "GET",
            f"/identity/slips/by-ref/{quote(reference, safe='')}/download",
            response_type="binary",
        )


class ManualServicesResource(_ResourceBase):
    def pricing(self) -> Any:
        return self._client._request("GET", "/manual-services/pricing")

    def upload_id(
        self,
        file_bytes: bytes,
        filename: str = "document.jpg",
        content_type: str = "application/octet-stream",
    ) -> Any:
        return self._client._request(
            "POST",
            "/manual-services/upload-id",
            files={"file": (filename, file_bytes, content_type)},
        )

    def submit(self, params: dict[str, Any]) -> Any:
        return self._client._request(
            "POST", "/manual-services/submit", json_body=_ensure_idempotency(params), idempotent=True
        )

    def history(self, **query: Any) -> Any:
        return self._client._request("GET", "/manual-services/history", params=query)

    def get(self, request_id: Union[int, str]) -> Any:
        return self._client._request("GET", f"/manual-services/{quote(str(request_id), safe='')}")

    def get_proof(self, request_id: Union[int, str]) -> Any:
        return self._client._request("GET", f"/manual-services/{quote(str(request_id), safe='')}/proof")


class PinsResource(_ResourceBase):
    def available(self, service_id: Union[int, str]) -> Any:
        return self._client._request("GET", f"/pins/available/{quote(str(service_id), safe='')}")

    def purchase(self, params: dict[str, Any]) -> Any:
        return self._client._request(
            "POST", "/pins/purchase", json_body=_ensure_idempotency(params), idempotent=True
        )

    def purchase_recharge_cards(self, params: dict[str, Any]) -> Any:
        return self._client._request(
            "POST",
            "/pins/recharge-cards/purchase",
            json_body=_ensure_idempotency(params),
            idempotent=True,
        )


class WalletResource(_ResourceBase):
    def balance(self) -> Any:
        return self._client._request("GET", "/wallet/balance")

    def transactions(self, **query: Any) -> Any:
        return self._client._request("GET", "/wallet/transactions", params=query)

    def get_transaction(self, reference: str) -> Any:
        return self._client._request("GET", f"/wallet/transactions/{quote(reference, safe='')}")

    def list_virtual_accounts(self) -> Any:
        return self._client._request("GET", "/wallet/virtual-accounts")

    def create_virtual_account(self, provider: str = "PAYMENTPOINT") -> Any:
        return self._client._request(
            "POST", "/wallet/virtual-accounts", json_body={"provider": provider}
        )


class BulkResource(_ResourceBase):
    def create_job(self, items: list[dict[str, Any]]) -> Any:
        return self._client._request("POST", "/bulk/jobs", json_body={"items": items})

    def create_job_from_csv(self, csv_bytes: Union[str, bytes], filename: str = "batch.csv") -> Any:
        raw = csv_bytes.encode("utf-8") if isinstance(csv_bytes, str) else csv_bytes
        return self._client._request(
            "POST", "/bulk/jobs", files={"file": (filename, raw, "text/csv")}
        )

    def get_job_status(self, job_id: Union[int, str]) -> Any:
        return self._client._request("GET", f"/bulk/jobs/{quote(str(job_id), safe='')}")

    def download_results(self, job_id: Union[int, str]) -> Any:
        return self._client._request(
            "GET", f"/bulk/jobs/{quote(str(job_id), safe='')}/download", response_type="text"
        )


class WebhooksResource(_ResourceBase):
    def configure(self, webhook_url: str) -> Any:
        return self._client._request(
            "POST", "/webhook/configure", json_body={"webhookUrl": webhook_url}
        )

    def get_config(self) -> Any:
        return self._client._request("GET", "/webhook/config")

    def test(self) -> Any:
        return self._client._request("POST", "/webhook/test", json_body={})

    def regenerate_secret(self) -> Any:
        return self._client._request("POST", "/webhook/regenerate-secret", json_body={})

    def logs(self, limit: int = 20) -> Any:
        return self._client._request("GET", "/webhook/logs", params={"limit": limit})


class Ufriends:
    """Synchronous client for Ufriends Developer API v1 (all 33 endpoints)."""

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 30.0,
        max_retries: int = 2,
        retry_base_delay: float = 0.4,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        if not api_key or not api_key.strip():
            raise ValueError("Ufriends API key is required (sk_test_... or sk_live_...).")
        self.api_key = api_key.strip()
        self.base_url = base_url.rstrip("/")
        self.is_sandbox = self.api_key.startswith("sk_test_")
        self.max_retries = max(0, max_retries)
        self.retry_base_delay = retry_base_delay
        self._http = httpx.Client(
            base_url=self.base_url,
            timeout=timeout,
            headers={"User-Agent": "ufriends-python/1.0.0"},
            transport=transport,
        )
        self.discovery = DiscoveryResource(self)
        self.services = ServicesResource(self)
        self.identity = IdentityResource(self)
        self.manual_services = ManualServicesResource(self)
        self.pins = PinsResource(self)
        self.wallet = WalletResource(self)
        self.bulk = BulkResource(self)
        self.webhooks = WebhooksResource(self)

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "Ufriends":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: Optional[dict[str, Any]] = None,
        params: Optional[dict[str, Any]] = None,
        files: Any = None,
        auth: bool = True,
        response_type: str = "json",
        idempotent: bool = False,
    ) -> Any:
        headers: dict[str, str] = {}
        if auth:
            headers["Authorization"] = f"Bearer {self.api_key}"
        if response_type == "json":
            headers["Accept"] = "application/json"

        can_retry = method.upper() == "GET" or idempotent
        attempts = self.max_retries + 1 if can_retry else 1

        for attempt in range(1, attempts + 1):
            resp = self._http.request(
                method,
                path,
                json=json_body if files is None else None,
                params=_clean_params(params),
                files=files,
                headers=headers,
            )
            if resp.status_code in RETRYABLE_STATUSES and attempt < attempts:
                retry_after = resp.headers.get("retry-after")
                delay = (
                    min(float(retry_after), 10.0)
                    if retry_after and retry_after.isdigit()
                    else self.retry_base_delay * (2 ** (attempt - 1))
                )
                time.sleep(delay)
                continue
            return _decode_response(resp, response_type)


class AsyncUfriends:
    """Asynchronous client for Ufriends Developer API v1 (ideal for FastAPI, CrewAI, LangGraph)."""

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 30.0,
        max_retries: int = 2,
        retry_base_delay: float = 0.4,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        if not api_key or not api_key.strip():
            raise ValueError("Ufriends API key is required (sk_test_... or sk_live_...).")
        self.api_key = api_key.strip()
        self.base_url = base_url.rstrip("/")
        self.is_sandbox = self.api_key.startswith("sk_test_")
        self.max_retries = max(0, max_retries)
        self.retry_base_delay = retry_base_delay
        self._http = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=timeout,
            headers={"User-Agent": "ufriends-python/1.0.0"},
            transport=transport,
        )
        self.discovery = DiscoveryResource(self)
        self.services = ServicesResource(self)
        self.identity = IdentityResource(self)
        self.manual_services = ManualServicesResource(self)
        self.pins = PinsResource(self)
        self.wallet = WalletResource(self)
        self.bulk = BulkResource(self)
        self.webhooks = WebhooksResource(self)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> "AsyncUfriends":
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.aclose()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: Optional[dict[str, Any]] = None,
        params: Optional[dict[str, Any]] = None,
        files: Any = None,
        auth: bool = True,
        response_type: str = "json",
        idempotent: bool = False,
    ) -> Any:
        headers: dict[str, str] = {}
        if auth:
            headers["Authorization"] = f"Bearer {self.api_key}"
        if response_type == "json":
            headers["Accept"] = "application/json"

        can_retry = method.upper() == "GET" or idempotent
        attempts = self.max_retries + 1 if can_retry else 1

        for attempt in range(1, attempts + 1):
            resp = await self._http.request(
                method,
                path,
                json=json_body if files is None else None,
                params=_clean_params(params),
                files=files,
                headers=headers,
            )
            if resp.status_code in RETRYABLE_STATUSES and attempt < attempts:
                retry_after = resp.headers.get("retry-after")
                delay = (
                    min(float(retry_after), 10.0)
                    if retry_after and retry_after.isdigit()
                    else self.retry_base_delay * (2 ** (attempt - 1))
                )
                await asyncio.sleep(delay)
                continue
            return _decode_response(resp, response_type)
