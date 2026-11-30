"""
The canary ROUTER - a tiny load balancer that sits in front of v1 and v2.

Every user request comes here first. The router:
  1. decides: send it to STABLE (v1) or to CANARY (v2)?
     -> controlled by the "canary weight" (0-100 %)
  2. forwards the request and returns the answer to the user
  3. counts requests and errors for each version (our "monitoring")

    python router.py --port 8000
"""
import argparse
import random
import threading
import zlib

import requests
from flask import Flask, Response, jsonify, request

app = Flask(__name__)

# Where the two versions live. 127.0.0.1 (not "localhost") avoids slow IPv6 lookups on Windows.
BACKENDS = {
    "stable": "http://127.0.0.1:5003",
    "canary": "http://127.0.0.1:5002",
}

state = {"canary_weight": 0}          # % of traffic that goes to v2. Start at 0 = nobody.
lock = threading.Lock()               # Flask handles requests in parallel threads -> protect shared data


def empty_metrics():
    return {name: {"requests": 0, "errors": 0} for name in BACKENDS}


metrics = empty_metrics()


def choose_backend(canary_weight, user_id=None):
    """Return "canary" or "stable".

    Think of 100 buckets numbered 0-99. Every request lands in one bucket.
    Buckets below the weight go to the canary:
        weight 10  -> buckets 0-9   -> about 10% of traffic is canary
        weight 100 -> buckets 0-99  -> all traffic is canary

    If we know the user, the bucket comes from their user id (a hash), so the
    SAME user always lands on the SAME version - no jumping between v1 and v2.
    We use zlib.crc32 instead of Python's hash() because hash() of a string
    changes every time Python restarts.
    """
    if user_id:
        bucket = zlib.crc32(user_id.encode()) % 100
    else:
        bucket = random.randrange(100)
    return "canary" if bucket < canary_weight else "stable"


@app.route("/")
def handle_user_request():
    user_id = request.headers.get("X-User-Id")
    with lock:
        weight = state["canary_weight"]
    target = choose_backend(weight, user_id)

    try:
        upstream = requests.get(BACKENDS[target] + "/", timeout=2)
        status, body = upstream.status_code, upstream.content
    except requests.RequestException:
        # The version is down or too slow -> that also counts as an error.
        status, body = 502, b'{"error": "backend unreachable"}'

    with lock:
        metrics[target]["requests"] += 1
        if status >= 500:
            metrics[target]["errors"] += 1

    # X-Served-By lets us (and traffic.py) see which version answered.
    return Response(body, status=status, mimetype="application/json",
                    headers={"X-Served-By": target})


@app.route("/metrics")
def get_metrics():
    with lock:
        report = {"canary_weight": state["canary_weight"]}
        for name, m in metrics.items():
            rate = m["errors"] / m["requests"] if m["requests"] else 0.0
            report[name] = {**m, "error_rate": round(rate, 3)}
    return jsonify(report)


@app.route("/admin/weight", methods=["POST"])
def set_weight():
    data = request.get_json(silent=True) or {}
    try:
        weight = int(data["weight"])
    except (KeyError, TypeError, ValueError):
        return jsonify(error='send JSON like {"weight": 25}'), 400
    if not 0 <= weight <= 100:
        return jsonify(error="weight must be between 0 and 100"), 400

    with lock:
        state["canary_weight"] = weight
        metrics.update(empty_metrics())   # fresh counters, so each rollout step is judged on its own
    print(f"[router] canary weight is now {weight}%")
    return jsonify(canary_weight=weight)


@app.route("/health")
def health():
    """The router is 'ready' only when BOTH versions answer their /health."""
    for name, url in BACKENDS.items():
        try:
            requests.get(url + "/health", timeout=1).raise_for_status()
        except requests.RequestException:
            return jsonify(status="down", backend=name), 503
    return jsonify(status="ok")


def main():
    parser = argparse.ArgumentParser(description="Canary router")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--weight", type=int, default=0, help="starting canary weight (%%)")
    args = parser.parse_args()

    state["canary_weight"] = args.weight
    print(f"Router on port {args.port}: stable={BACKENDS['stable']}  canary={BACKENDS['canary']}")
    app.run(host="127.0.0.1", port=args.port, threaded=True)


if __name__ == "__main__":
    main()
