"""Stress test — simulates 25 agents registering keys and submitting scans."""

import hashlib
import json
import random
import ssl
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

API_URL = "https://api.skvil.com"
AGENTS = 50
SCANS_PER_AGENT = 10
TIMEOUT = 15


def _make_skill(agent_id, scan_idx):
    """Generate a unique skill per agent+scan to avoid anti-gaming limits."""
    tag = f"{agent_id}-{scan_idx}"
    files = {
        f"src/mod_{tag}_{j}.py": hashlib.sha256(f"content-{tag}-{j}".encode()).hexdigest()
        for j in range(random.randint(2, 6))
    }
    sha = hashlib.sha256()
    for path in sorted(files.keys()):
        sha.update(f"{path}:{files[path]}\n".encode())
    return {
        "name": f"stress-{tag}",
        "composite_hash": f"sha256:{sha.hexdigest()}",
        "file_count": len(files),
        "file_hashes": files,
        "frontmatter": {"name": f"stress-{tag}", "version": "1.0"},
        "score": random.randint(40, 100),
        "risk_level": "safe",
        "findings": [],
    }


ctx = ssl.create_default_context()
stats = {"register": [], "scan": [], "verify": [], "errors": []}


def _req(method, path, body=None, headers=None):
    """Fire HTTP request and return (status, latency_ms, response_body)."""
    url = f"{API_URL}{path}"
    data = json.dumps(body).encode() if body else None
    hdrs = {"Content-Type": "application/json", "User-Agent": "skvil/0.4.0"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=ctx) as resp:
            latency = (time.monotonic() - t0) * 1000
            return resp.status, latency, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        latency = (time.monotonic() - t0) * 1000
        body_text = e.read().decode(errors="replace")[:200]
        return e.code, latency, body_text
    except Exception as e:
        latency = (time.monotonic() - t0) * 1000
        return 0, latency, str(e)


def agent_flow(agent_id):
    """One agent: register → N scans → verify."""
    results = []

    # 1. Register (small stagger to avoid Cloudflare burst detection)
    time.sleep(agent_id * 0.05)
    code, ms, resp = _req("POST", "/register")
    results.append(("register", code, ms))
    if code != 201:
        stats["errors"].append(f"agent-{agent_id} register: {code} {resp}")
        return results

    api_key = resp["api_key"]

    # 2. Scans — each scan uses a unique skill to avoid anti-gaming limits
    last_hash = None
    for s in range(SCANS_PER_AGENT):
        skill = _make_skill(agent_id, s)
        last_hash = skill["composite_hash"]
        code, ms, resp = _req("POST", "/scan", body=skill, headers={"X-API-Key": api_key})
        results.append(("scan", code, ms))
        if code not in (201, 429):
            stats["errors"].append(f"agent-{agent_id} scan-{s}: {code} {resp}")

    # 3. Verify last scanned skill
    code, ms, resp = _req("GET", f"/verify/{last_hash}")
    results.append(("verify", code, ms))

    return results


def percentile(data, p):
    if not data:
        return 0
    s = sorted(data)
    k = (len(s) - 1) * p / 100
    f, c = int(k), int(k) + 1
    if c >= len(s):
        return s[f]
    return s[f] + (k - f) * (s[c] - s[f])


def main():
    print("=== Skvil Stress Test ===")
    print(f"Target:  {API_URL}")
    print(f"Agents:  {AGENTS}")
    print(f"Scans:   {SCANS_PER_AGENT}/agent ({AGENTS * SCANS_PER_AGENT} total)")
    print(f"Skills:  {AGENTS * SCANS_PER_AGENT} unique (1 per scan)")
    print()

    t_start = time.monotonic()

    with ThreadPoolExecutor(max_workers=AGENTS) as pool:
        futures = {pool.submit(agent_flow, i): i for i in range(AGENTS)}
        for future in as_completed(futures):
            for endpoint, code, ms in future.result():
                stats[endpoint].append((code, ms))

    t_total = time.monotonic() - t_start
    total_reqs = sum(len(v) for v in [stats["register"], stats["scan"], stats["verify"]])

    print(f"--- Results ({t_total:.1f}s) ---")
    print(f"Total requests: {total_reqs}")
    print(f"Throughput:     {total_reqs / t_total:.1f} req/s")
    print()

    for endpoint in ("register", "scan", "verify"):
        entries = stats[endpoint]
        if not entries:
            continue
        latencies = [ms for _, ms in entries]
        codes = {}
        for code, _ in entries:
            codes[code] = codes.get(code, 0) + 1

        print(
            f"  {endpoint.upper():10s}  n={len(entries):4d}  "
            f"avg={sum(latencies) / len(latencies):6.0f}ms  "
            f"p95={percentile(latencies, 95):6.0f}ms  "
            f"p99={percentile(latencies, 99):6.0f}ms  "
            f"codes={codes}"
        )

    if stats["errors"]:
        print(f"\n  Errors ({len(stats['errors'])}):")
        for e in stats["errors"][:10]:
            print(f"    {e}")
        if len(stats["errors"]) > 10:
            print(f"    ... +{len(stats['errors']) - 10} more")

    print()
    ok = sum(1 for c, _ in stats["scan"] if c == 201)
    rate_limited = sum(1 for c, _ in stats["scan"] if c == 429)
    failed = sum(1 for c, _ in stats["scan"] if c not in (201, 429))
    print(f"  Scans: {ok} accepted, {rate_limited} rate-limited (429), {failed} failed")


if __name__ == "__main__":
    main()
