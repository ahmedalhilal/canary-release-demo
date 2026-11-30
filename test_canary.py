"""Unit tests - run with:  pytest -v"""
import random

from canary_controller import evaluate
from router import app, choose_backend


# ---------- traffic splitting ----------

def test_weight_0_sends_everyone_to_stable():
    assert all(choose_backend(0) == "stable" for _ in range(1000))


def test_weight_100_sends_everyone_to_canary():
    assert all(choose_backend(100) == "canary" for _ in range(1000))


def test_weight_10_sends_about_10_percent_to_canary():
    random.seed(42)
    canary_hits = sum(choose_backend(10) == "canary" for _ in range(10_000))
    assert 800 < canary_hits < 1200          # roughly 10%, randomness allowed


def test_same_user_always_gets_same_version():
    first = choose_backend(30, user_id="user-42")
    assert all(choose_backend(30, user_id="user-42") == first for _ in range(100))


# ---------- the decision rule ----------

def metrics(canary_requests, canary_errors):
    return {"canary": {"requests": canary_requests, "errors": canary_errors}}


def test_healthy_canary_passes():
    healthy, _ = evaluate(metrics(50, 1), max_error_rate=0.05, min_requests=10)
    assert healthy                                   # 2% errors < 5%


def test_buggy_canary_fails():
    healthy, _ = evaluate(metrics(50, 15), max_error_rate=0.05, min_requests=10)
    assert not healthy                               # 30% errors > 5%


def test_too_little_data_is_not_trusted():
    healthy, _ = evaluate(metrics(3, 0), max_error_rate=0.05, min_requests=10)
    assert not healthy                               # 0 errors, but only 3 requests


# ---------- the router's admin API ----------

def test_router_rejects_invalid_weight():
    client = app.test_client()
    assert client.post("/admin/weight", json={"weight": 150}).status_code == 400
    assert client.post("/admin/weight", json={"weight": 25}).status_code == 200
