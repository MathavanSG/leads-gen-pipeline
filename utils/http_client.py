import random
import time

import httpx

from utils.rate_limiter import exponential_backoff

_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15",
]


def make_client() -> httpx.Client:
    return httpx.Client(
        headers={
            "User-Agent": random.choice(_USER_AGENTS),
            "Accept-Language": "en-US,en;q=0.9",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        },
        timeout=httpx.Timeout(connect=8.0, read=20.0, write=5.0, pool=5.0),
        limits=httpx.Limits(max_connections=5, max_keepalive_connections=2),
        follow_redirects=True,
    )


def get_with_retry(client: httpx.Client, url: str, max_retries: int = 3) -> httpx.Response:
    for attempt in range(max_retries):
        try:
            resp = client.get(url)
            if resp.status_code == 429:
                time.sleep(exponential_backoff(attempt, base=2.0, max_wait=32.0))
                continue
            resp.raise_for_status()
            return resp
        except httpx.TransportError:
            if attempt == max_retries - 1:
                raise
            time.sleep(exponential_backoff(attempt))
    raise RuntimeError(f"Max retries exceeded for {url}")
