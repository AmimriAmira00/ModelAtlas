"""Fixed public sources only. Resolve once, pin the peer, keep TLS hostname checks."""
import hashlib
import http.client
import ipaddress
import json
import re
import socket
import ssl
import time
from decimal import Decimal
from email.utils import parsedate_to_datetime
from urllib.robotparser import RobotFileParser

from app.discovery.index import clean


SOURCES = {
    "openrouter": ("openrouter.ai", "/api/v1/models", "OpenRouter"),
    "ollama_docs": ("docs.ollama.com", "/llms.txt", "Ollama"),
}


class Throttled(Exception):
    pass


def fetch(source, robots=False):
    host, path, _ = SOURCES[source]
    ips = [ipaddress.ip_address(r[4][0]) for r in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)]
    if not ips or any(not ip.is_global or ip.is_multicast for ip in ips):
        raise ValueError("Blocked address")
    conn = http.client.HTTPSConnection(host, timeout=10, context=ssl.create_default_context())
    conn._create_connection = lambda *a, **kw: socket.create_connection((str(ips[0]), 443), timeout=10)
    try:
        conn.request("GET", "/robots.txt" if robots else path, headers={"User-Agent": "ModelAtlas/7"})
        response = conn.getresponse()
        if response.status in (429, 503):
            retry = response.getheader("Retry-After") or "86400"
            try:
                seconds = int(retry) if retry.isdigit() else parsedate_to_datetime(retry).timestamp() - time.time()
            except (ValueError, TypeError, OverflowError):
                seconds = 86400
            raise Throttled(max(86400, min(seconds, 315360000)))
        expected = "application/json" if source == "openrouter" and not robots else "text/plain"
        if response.status != 200 or response.headers.get_content_type() != expected:
            raise ValueError("Access or content type rejected")
        data = bytearray()
        start = time.monotonic()
        while chunk := response.read1(65536):
            data.extend(chunk)
            if len(data) > 4_000_000 or time.monotonic() - start > 25:
                raise ValueError("Source exceeds limits")
        return data.decode("utf-8")
    finally:
        conn.close()


def listing(body):
    rows = json.loads(body)["data"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 5000:
        raise ValueError("Invalid listing")
    observations = {}
    for row in rows:
        key = row["id"]
        if not re.fullmatch(r"[A-Za-z0-9./:_-]{1,200}", key) or key in observations or not clean(key):
            raise ValueError("Invalid identity")
        delta = {}
        context = row.get("context_length")
        if type(context) is int and 0 < context < 2**31:
            delta["context_window"] = context
        params = row.get("supported_parameters")
        if isinstance(params, list):
            delta.update(tool_calling="tools" in params, structured_output="structured_outputs" in params)
        if row.get("expiration_date"):
            delta["expiration_date"] = clean(row["expiration_date"])[:40]
        pricing = row.get("pricing") or {}
        for field, external in (("input_price", "prompt"), ("output_price", "completion")):
            value = str(pricing.get(external))
            if re.fullmatch(r"\d{1,3}(?:\.\d{1,14})?", value):
                delta[field] = str((Decimal(value) * 1000000).normalize())
        if {"input_price", "output_price"} <= delta.keys():
            delta.update(currency="USD", pricing_unit="per_1M_tokens")
            delta["zero_token_prices"] = all(Decimal(delta[k]) == 0 for k in ("input_price", "output_price"))
        if key.endswith(":free"):
            delta["free_variant"] = True
        observations[key] = delta
    return observations


def collect(source):
    if source == "openrouter":
        return listing(fetch(source))
    host, path, _ = SOURCES[source]
    rules = RobotFileParser()
    rules.parse(fetch(source, robots=True).splitlines())
    if not rules.can_fetch("ModelAtlas", f"https://{host}{path}") or rules.crawl_delay("ModelAtlas") or rules.request_rate("ModelAtlas"):
        raise ValueError("Access restricted")
    data = fetch(source)
    excerpt = clean(data)
    if not excerpt or "<" in data or "\x00" in data:
        raise ValueError("Unsafe document")
    return {"documentation": dict(excerpt=excerpt, digest=hashlib.sha256(data.encode()).hexdigest())}
