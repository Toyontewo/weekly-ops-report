"""Tiny JSON-over-HTTP helper on the standard library, with retries.

Secrets travel in headers only, so URLs (which end up in error messages and
CI logs) never contain a key or token.
"""

import json
import time
import urllib.error
import urllib.request

RETRYABLE = {429, 500, 502, 503, 504, 529}


class HttpError(RuntimeError):
    pass


def request_json(method, url, headers=None, body=None, retries=3, timeout=30):
    data = json.dumps(body).encode() if body is not None else None
    hdrs = {"Accept": "application/json", "User-Agent": "weekly-ops-report/1.0"}
    if data is not None:
        hdrs["Content-Type"] = "application/json"
    hdrs.update(headers or {})

    for attempt in range(retries):
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:500]
            if e.code in RETRYABLE and attempt < retries - 1:
                retry_after = e.headers.get("Retry-After", "")
                time.sleep(min(int(retry_after), 60) if retry_after.isdigit() else 2 ** attempt * 2)
                continue
            raise HttpError(f"{method} {url} -> HTTP {e.code}: {detail}") from None
        except urllib.error.URLError as e:
            if attempt < retries - 1:
                time.sleep(2 ** attempt * 2)
                continue
            raise HttpError(f"{method} {url} -> {e.reason}") from None
