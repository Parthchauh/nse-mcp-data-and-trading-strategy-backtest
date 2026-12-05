"""Small read-only client for the documented official NSE historical MCP.

Responses are cached verbatim. A successful transport is not proof that the
upstream dataset is complete: callers must examine error/warning fields.
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.request
import urllib.error
import threading
from datetime import datetime, timezone
from pathlib import Path

URL = "https://mcp.nseindia.in/bhavcopy/cm/mcp"
DATA = Path(__file__).resolve().parent / "data"
READ_TOOLS = {
    "get_stock_history", "get_corporate_actions", "get_index_history",
    "get_cache_status", "get_top_by_volume", "get_market_breadth",
    "nse_lookup_symbol", "search_symbols", "get_index_snapshot",
}
_HTTP_CLIENT = None
_CLIENT_LOCK = threading.Lock()


def _pooled_client():
    """Reuse connections while honoring normal inherited proxy settings."""
    global _HTTP_CLIENT
    with _CLIENT_LOCK:
        if _HTTP_CLIENT is None:
            import httpx
            _HTTP_CLIENT = httpx.Client(
                trust_env=True,
                limits=httpx.Limits(max_connections=4, max_keepalive_connections=4,
                                    keepalive_expiry=60), timeout=45)
    return _HTTP_CLIENT


def unpack(envelope):
    if "error" in envelope:
        raise RuntimeError(str(envelope["error"]))
    result = envelope.get("result", envelope)
    if result.get("isError"):
        raise RuntimeError(str(result.get("content")))
    if "structuredContent" in result:
        return result["structuredContent"]
    values = []
    for content in result.get("content", []):
        if content.get("type") == "text":
            try:
                values.append(json.loads(content["text"]))
            except json.JSONDecodeError:
                values.append(content["text"])
    return values[0] if len(values) == 1 else values or result


def call_tool(name, arguments, *, force=False, timeout=45, attempts=3):
    if name not in READ_TOOLS:
        raise ValueError("Only explicitly permitted read-only tools are supported")
    payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": name, "arguments": arguments}}
    serialized = json.dumps(payload, sort_keys=True).encode()
    key = hashlib.sha256(serialized).hexdigest()[:24]
    directory = DATA / "raw" / name
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{key}.json"
    if path.exists() and not force:
        return unpack(json.loads(path.read_text())["response"])
    for attempt in range(attempts):
        request = urllib.request.Request(
            URL, data=serialized,
            headers={"Content-Type": "application/json",
                     "Accept": "application/json, text/event-stream",
                     "MCP-Protocol-Version": "2025-11-25"})
        try:
            try:
                response = _pooled_client().post(URL, content=serialized,
                                                headers=dict(request.header_items()),
                                                timeout=timeout)
                if response.status_code >= 400:
                    raise urllib.error.HTTPError(URL, response.status_code,
                                                 response.reason_phrase,
                                                 response.headers, None)
                body = response.text
            except ImportError:
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    body = response.read().decode()
            if body.lstrip().startswith("data:"):
                messages = [json.loads(line[5:].strip()) for line in body.splitlines()
                            if line.startswith("data:") and line[5:].strip()]
                envelope = next(x for x in messages if x.get("id") == 1)
            else:
                envelope = json.loads(body)
            record = {"source": URL, "fetched_at": datetime.now(timezone.utc).isoformat(),
                      "request": payload, "response": envelope,
                      "response_sha256": hashlib.sha256(body.encode()).hexdigest()}
            path.write_text(json.dumps(record, indent=2))
            return unpack(envelope)
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == attempts - 1:
                raise
            retry = exc.headers.get("Retry-After", "")
            delay = min(30, float(retry)) if retry.isdigit() else 2 ** (attempt + 1)
            time.sleep(delay)
        except (TimeoutError, urllib.error.URLError):
            if attempt == attempts - 1:
                raise
            time.sleep(2 ** (attempt + 1))
    raise RuntimeError("No response")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("tool", choices=sorted(READ_TOOLS))
    parser.add_argument("arguments", help="JSON object containing observed tool arguments")
    args = parser.parse_args()
    print(json.dumps(call_tool(args.tool, json.loads(args.arguments)), indent=2))
