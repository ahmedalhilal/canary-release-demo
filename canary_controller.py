"""
The canary CONTROLLER - automates the whole rollout.

For each step (default 10% -> 25% -> 50% -> 100%):
  1. tell the router: "send X% of traffic to the canary (v2)"
  2. let traffic flow (here: simulated users from traffic.py)
  3. read the router's metrics
  4. canary healthy?  yes -> go to the next step
                      no  -> ROLLBACK (weight back to 0%) and stop

Exit code 0 = promoted, 1 = rolled back. In GitHub Actions a non-zero exit
code makes the pipeline fail (red), so a bad release is visible to everyone.

    python canary_controller.py
    python canary_controller.py --steps 5 20 100 --max-error-rate 0.02
"""
import argparse
import sys
import time

import requests

from traffic import send_traffic

ROUTER_URL = "http://127.0.0.1:8000"


def evaluate(metrics, max_error_rate, min_requests):
    """The decision rule. Returns (is_healthy, reason).

    Kept as a pure function (no network) so it is easy to unit-test.
    """
    canary = metrics["canary"]
    if canary["requests"] < min_requests:
        return False, (f"only {canary['requests']} canary requests - "
                       f"not enough data to trust it (need {min_requests})")

    error_rate = canary["errors"] / canary["requests"]
    if error_rate > max_error_rate:
        return False, f"canary error rate {error_rate:.1%} is above the limit {max_error_rate:.1%}"
    return True, f"canary error rate {error_rate:.1%} is within the limit {max_error_rate:.1%}"


def set_weight(router_url, weight):
    r = requests.post(f"{router_url}/admin/weight", json={"weight": weight}, timeout=5)
    r.raise_for_status()


def read_metrics(router_url):
    return requests.get(f"{router_url}/metrics", timeout=5).json()


def wait_until_ready(router_url, timeout=20):
    """Wait until the router AND both versions are up (useful in CI)."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if requests.get(f"{router_url}/health", timeout=2).status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(0.5)
    sys.exit("Not ready: start app.py (v1 on 5003, v2 on 5002) and router.py (8000) first.")


def main():
    parser = argparse.ArgumentParser(description="Automated canary rollout")
    parser.add_argument("--router", default=ROUTER_URL)
    parser.add_argument("--steps", type=int, nargs="+", default=[10, 25, 50, 100],
                        help="canary weights to go through, in %%")
    parser.add_argument("--requests-per-step", type=int, default=300)
    parser.add_argument("--max-error-rate", type=float, default=0.05,
                        help="roll back if canary errors exceed this (0.05 = 5%%)")
    parser.add_argument("--min-requests", type=int, default=10,
                        help="minimum canary requests needed to make a decision")
    parser.add_argument("--pause", type=float, default=1.0, help="seconds between steps")
    args = parser.parse_args()

    wait_until_ready(args.router)
    print("=== Canary rollout of v2 ===")

    for number, weight in enumerate(args.steps, start=1):
        print(f"\nStep {number}/{len(args.steps)}: sending {weight}% of traffic to the canary (v2)")
        set_weight(args.router, weight)
        send_traffic(args.requests_per_step, args.router)
        m = read_metrics(args.router)

        for name in ("stable", "canary"):
            print(f"  {name:7} {m[name]['requests']:4} requests  {m[name]['errors']:3} errors")

        healthy, reason = evaluate(m, args.max_error_rate, args.min_requests)
        if not healthy:
            print(f"  [FAIL] {reason}")
            set_weight(args.router, 0)
            print("\nROLLBACK: canary weight set back to 0%. Every user is on v1 again.")
            return 1

        print(f"  [OK]   {reason}")
        time.sleep(args.pause)

    print("\nPROMOTED: v2 passed every step and now gets 100% of traffic.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
