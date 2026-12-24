# SalonGym · Stateful small-business evaluation lab

**An independent portfolio project by Christopher Bryan, not affiliated with any employer or proprietary evaluation project.** Every business record is generated synthetically. An agent can operate a salon and head spa over a calendar, while an evaluator independently reconstructs what happened from its committed actions.

![Rendered workbench, after a successful compound task](artifacts/dashboard-desktop.png)

## What makes it different

Most task collections evaluate a response against a static fixture. SalonGym makes the environment itself executable: a request changes durable business state, changes have accounting and inventory consequences, and the evaluator checks a complete transaction history. The analogy is a bank's independent reconciliation system: a balanced total alone is not enough; every entry must have an independently justified source, and unintended but financially valid actions still fail the task.

- 30-day plans: services, staff qualifications and shifts, 64 fictional clients, bookings, deposits, no-show fees, retail, restocking, refunds, and payroll; **no real money**.
- 10 typed action tools with integer-cent accounting, SQLite atomic transitions, idempotent request IDs and optimistic version control.
- Repeatable plans and a SHA-256 event chain. An independently written replay implementation reconstructs every materialized state and journal line, validates every event's state hash, and checks inventory/deposit/revenue/payroll conservation.
- 80 development tasks across 10 families, including explicit multi-step tasks, generated from seeded world snapshots.
- Evaluator checks start-state binding, exact requested operations, and independent business integrity. Extra valid mutations are failures, not partial credit.
- Agent-mode API does not expose grader, answers, or reset functionality. A separate trusted evaluator accepts the resulting export. For real benchmark isolation, deploy only the runtime files in the agent sandbox, and keep the evaluator contract/code in a separate sandbox. The combined **demo** is intentionally not a security boundary.

## Verified results

See [benchmark receipt](artifacts/benchmark.json), [HTTP receipt](artifacts/http-smoke.json) and [rendered UI receipt](artifacts/ui-audit.json).

| Check | Result |
|---|---:|
| Reference runs | 80/80 passed |
| No-op controls | 80/80 rejected |
| Journal, state, reference-data and chain mutations | 800/800 rejected |
| Legal but wrong or extraneous actions | 160/160 rejected |
| Benchmark checks, including transaction and restart tests | 1,143/1,143 |
| Seeded independent month simulations and exact replays | 3 × 30 days |
| Actual HTTP agent-mode end-to-end checks | 13/13 |
| Desktop + mobile rendered interaction checks | 9/9 |
| Learned policies / LLMs run | 0 |

The three 30-day simulations each replayed byte-identical states and day-boundary commitments from the same seed. All evidence is local synthetic development evidence, not model performance, blind benchmark accuracy, or paid production deployment.

## Run locally (Python 3.11+; standard library)

From this directory:

```sh
python -m salongym.server --mode demo --port 8765
```

Open http://127.0.0.1:8765. Pick a scenario and variant, execute tool actions, inspect business state, then grade. The visible evidence counters are read from the saved report, not mocked. The server binds only to loopback and is not a production service.

Recreate development evidence (typically ~2 minutes on a laptop or cloud CPU):

```sh
python -m salongym.bench artifacts/benchmark.json
PYTHONPATH=. python tests/http_smoke.py
```

## Agent/evaluator split

Use two non-nested directories. Prepare a local synthetic scenario:

```sh
python -m salongym.cli prepare compound 0 --agent-dir ./agent-run --evaluator-dir ./trusted-run
python -m salongym.server --mode agent --database ./agent-run/world.sqlite --task-file ./agent-run/task.json
```

The agent tool API includes `GET /api/task`, `GET /api/tools`, `GET /api/state`, `POST /api/action`, and `GET /api/export`. Example body:

```json
{"operation":"restock","args":{"sku":"shampoo","qty":2},"ref":"request-001","expected_version":67}
```

Read the current version instead of assuming the example value. Calls with a stale version, duplicate key with different parameters, invalid stock, conflicting staff bookings, or invalid refunds are rejected atomically. Exact repeated requests are idempotent.

After the run, export the world and grade outside the agent runtime:

```sh
curl -fsS http://127.0.0.1:8765/api/export > submission.json
python -m salongym.cli grade --contract trusted-run/contract.json --submission submission.json
```

See [architecture and evidence](docs/ARCHITECTURE.md) and [deployment and limitations](docs/DEPLOYMENT.md). No employer data, live customer records, payment processors, credentials, or external services are required. This is a standalone source-available evaluation sample, not an employer-assigned test.
