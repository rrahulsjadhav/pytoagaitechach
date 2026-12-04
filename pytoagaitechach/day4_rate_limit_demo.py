"""Show server-side rate limits, client concurrency caps, and async retries."""

import asyncio
import random
import time
from dataclasses import dataclass
from typing import ClassVar

import httpx


@dataclass
class FetchReport:
    items: list[dict[str, int | str]]
    errors: list[Exception]
    elapsed: float
    requests: int
    retries: int
    rate_limited: int
    server_peak: int


class RateLimitFetchDemo:
    """Fetch mock items from a server that rejects excess in-flight requests."""

    RETRYABLE_STATUS_CODES: ClassVar[frozenset[int]] = frozenset(
        {429, 500, 502, 503, 504}
    )

    def __init__(
        self,
        *,
        item_count: int = 100,
        server_limit: int = 10,
        response_delay: float = 0.05,
        retry_after: float = 0.05,
    ) -> None:
        if item_count < 1:
            raise ValueError("item_count must be at least 1")
        if server_limit < 1:
            raise ValueError("server_limit must be at least 1")
        self.item_count = item_count
        self.server_limit = server_limit
        self.response_delay = response_delay
        self.retry_after = retry_after
        self._reset_stats()

    def _reset_stats(self) -> None:
        self._in_flight = 0
        self._server_peak = 0
        self._requests = 0
        self._rate_limited = 0
        self._retries = 0

    async def _mock_server(self, request: httpx.Request) -> httpx.Response:
        self._requests += 1
        if self._in_flight >= self.server_limit:
            self._rate_limited += 1
            return httpx.Response(
                429,
                headers={"Retry-After": str(self.retry_after)},
            )

        self._in_flight += 1
        self._server_peak = max(self._server_peak, self._in_flight)
        try:
            await asyncio.sleep(self.response_delay)
            item_id = int(request.url.path.rsplit("/", 1)[-1])
            return httpx.Response(
                200,
                json={"id": item_id, "title": f"Item {item_id}"},
            )
        finally:
            self._in_flight -= 1

    def _make_client(self, connection_limit: int) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=httpx.MockTransport(self._mock_server),
            base_url="https://mock.atlas",
            limits=httpx.Limits(
                max_connections=connection_limit,
                max_keepalive_connections=connection_limit,
            ),
            timeout=5.0,
        )

    async def aget_with_retry(
        self,
        client: httpx.AsyncClient,
        path: str,
        semaphore: asyncio.Semaphore,
        *,
        max_attempts: int = 10,
    ) -> httpx.Response:
        """Retry transient failures; release the semaphore during backoff."""
        for attempt in range(max_attempts):
            try:
                # Limit only the network attempt. Backoff must not occupy a slot.
                async with semaphore:
                    response = await client.get(path)
            except httpx.TransportError:
                response = None

            if (
                response is not None
                and response.status_code not in self.RETRYABLE_STATUS_CODES
            ):
                response.raise_for_status()
                return response

            if attempt == max_attempts - 1:
                if response is not None:
                    response.raise_for_status()
                raise httpx.TransportError(
                    f"{path}: transport failed after {max_attempts} attempts"
                )

            self._retries += 1
            retry_after = response.headers.get("Retry-After") if response else None
            if retry_after is not None:
                try:
                    wait = max(0.0, float(retry_after)) + random.uniform(0.0, 0.02)
                except ValueError:
                    wait = 0.05 * (2**attempt)
            else:
                wait = random.uniform(0.0, min(0.5, 0.05 * (2**attempt)))
            await asyncio.sleep(wait)

        raise AssertionError("retry loop exited unexpectedly")

    async def fetch_many(
        self,
        *,
        concurrency: int,
        retry: bool,
    ) -> FetchReport:
        if concurrency < 1:
            raise ValueError("concurrency must be at least 1")

        self._reset_stats()
        semaphore = asyncio.Semaphore(concurrency)
        started = time.perf_counter()

        async with self._make_client(concurrency) as client:

            async def fetch_one(item_id: int) -> dict[str, int | str]:
                path = f"/items/{item_id}"
                if retry:
                    response = await self.aget_with_retry(client, path, semaphore)
                else:
                    async with semaphore:
                        response = await client.get(path)
                    response.raise_for_status()
                return response.json()

            results = await asyncio.gather(
                *(fetch_one(item_id) for item_id in range(self.item_count)),
                return_exceptions=True,
            )

        elapsed = time.perf_counter() - started
        items = [result for result in results if isinstance(result, dict)]
        errors = [result for result in results if isinstance(result, Exception)]
        return FetchReport(
            items=items,
            errors=errors,
            elapsed=elapsed,
            requests=self._requests,
            retries=self._retries,
            rate_limited=self._rate_limited,
            server_peak=self._server_peak,
        )


def show_report(label: str, report: FetchReport) -> None:
    print(
        f"{label:<20} "
        f"items={len(report.items):3}/{len(report.items) + len(report.errors)}, "
        f"429s={report.rate_limited:3}, retries={report.retries:3}, "
        f"server_peak={report.server_peak:2}, elapsed={report.elapsed:.2f}s"
    )
    if report.errors:
        print(f"  first error: {report.errors[0]}")


async def main() -> None:
    demo = RateLimitFetchDemo()

    show_report("cap 10, no retry", await demo.fetch_many(concurrency=10, retry=False))
    show_report("cap 20, no retry", await demo.fetch_many(concurrency=20, retry=False))
    retried = await demo.fetch_many(concurrency=20, retry=True)
    show_report("cap 20, retry", retried)

    if len(retried.items) != demo.item_count:
        raise RuntimeError(
            f"Expected {demo.item_count} items after retries; got {len(retried.items)}"
        )


if __name__ == "__main__":
    asyncio.run(main())
