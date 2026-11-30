"""
Simulated USERS: send requests to the router and count which version answered.

    python traffic.py --requests 100
"""
import argparse
import random
from collections import Counter

import requests

ROUTER_URL = "http://127.0.0.1:8000"


def send_traffic(n, router_url=ROUTER_URL, users=1000):
    """Send n requests, each from a random user (user-0 ... user-999).

    Returns a Counter like:
        {("stable", 200): 88, ("canary", 200): 11, ("canary", 500): 1}
    """
    results = Counter()
    for _ in range(n):
        user = f"user-{random.randrange(users)}"
        r = requests.get(router_url + "/", headers={"X-User-Id": user}, timeout=5)
        results[(r.headers.get("X-Served-By", "?"), r.status_code)] += 1
    return results


def main():
    parser = argparse.ArgumentParser(description="Send fake user traffic to the router")
    parser.add_argument("--requests", type=int, default=100)
    parser.add_argument("--router", default=ROUTER_URL)
    args = parser.parse_args()

    results = send_traffic(args.requests, args.router)
    total = sum(results.values())
    print(f"Sent {total} requests:")
    for (version, status), count in sorted(results.items()):
        print(f"  {version:7} HTTP {status}: {count:4}  ({count / total:.0%})")


if __name__ == "__main__":
    main()
