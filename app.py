"""
A tiny web service that we run as TWO versions at the same time:

    v1 = the STABLE version (what users have today)
    v2 = the NEW release we want to test carefully (the "canary")

Start them on two different ports:

    python app.py --version v1 --port 5003
    python app.py --version v2 --port 5002                    # healthy v2
    python app.py --version v2 --port 5002 --error-rate 0.3   # buggy v2 (30% of requests fail)
"""
import argparse
import random

from flask import Flask, jsonify

app = Flask(__name__)

# Settings for this running copy. main() fills them in from the command line.
CONFIG = {"version": "v1", "error_rate": 0.0}

MESSAGES = {
    "v1": "Hello! You are using the stable version.",
    "v2": "Hello! You are using the NEW version (now with dark mode).",
}


@app.route("/")
def home():
    # Simulated bug: with probability `error_rate` this request "crashes".
    if random.random() < CONFIG["error_rate"]:
        return jsonify(error=f"Something broke in {CONFIG['version']}"), 500

    return jsonify(
        version=CONFIG["version"],
        message=MESSAGES.get(CONFIG["version"], "Hello!"),
    )


@app.route("/health")
def health():
    # Note: even the buggy v2 says "ok" here. A basic health check only proves
    # the process is alive - it does NOT prove real users are happy.
    # That is exactly why we watch the canary's real error rate instead.
    return jsonify(status="ok", version=CONFIG["version"])


def main():
    parser = argparse.ArgumentParser(description="Demo web service (v1 or v2)")
    parser.add_argument("--version", default="v1", help="v1 or v2")
    parser.add_argument("--port", type=int, default=5003)
    parser.add_argument("--error-rate", type=float, default=0.0,
                        help="fraction of requests that fail, e.g. 0.3 = 30%%")
    args = parser.parse_args()

    CONFIG["version"] = args.version
    CONFIG["error_rate"] = args.error_rate
    print(f"Starting {args.version} on port {args.port} (error rate {args.error_rate:.0%})")
    app.run(host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
