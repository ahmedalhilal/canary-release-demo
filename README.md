# Canary release demo (Python)

A new version (v2) gets a small share of real traffic first. If it stays healthy, it gets more;
if it breaks, traffic goes straight back to the old version (v1).

```
 users ──► router :8000 ──(90%)──► v1 stable :5003
                       └─(10%)──► v2 canary :5002
              ▲
   canary_controller.py: 10% → 25% → 50% → 100%, or rollback to 0%
```

## Run it locally

```bash
python -m venv venv
# Windows: venv\Scripts\activate      Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
pytest -v
```

Then open 4 terminals (activate the venv in each):

| Terminal | Command |
|---|---|
| 1 | `python app.py --version v1 --port 5003` |
| 2 | `python app.py --version v2 --port 5002` (healthy) or add `--error-rate 0.3` (buggy) |
| 3 | `python router.py --port 8000` |
| 4 | `python canary_controller.py` |

Live metrics: http://127.0.0.1:8000/metrics

## CI/CD

`.github/workflows/canary.yml` runs the tests and the rollout on every push.
Actions → Canary release → Run workflow → choose `0.3` to watch a bad release get rolled back (red run).
