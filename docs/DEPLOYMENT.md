# Safe local deployment

The demo is a development app, with a local evaluation button and reset control. It must never be exposed as an open internet service. Agent mode deliberately omits evaluator/reset/report routes, and the runtime can be assembled without task compiler or grader files.

For separated evaluation, build the agent runtime with only `salongym/__init__.py`, `salongym/engine.py`, `salongym/server.py`, `world.sqlite`, and `task.json`, with no hidden contract. Use an isolated, non-root, network-restricted container or process namespace; mount only the specific agent run's data, keep the evaluator outside that namespace, and export the result through an authorized bridge. Keep the trusted original contract immutable, and apply CPU, memory, filesystem and wall-clock limits externally. This package does not claim to have deployed hostile multi-tenant containment; process-local HTTP routing is not an adversarial OS boundary.

Build the grader runtime separately with `audit.py`, `grade.py`, the original contract and exported result. It should not execute agent-submitted code or trust agent-produced receipts. The development source includes reference tasks, so it is not a blind benchmark. An evaluator can privately author new task fixtures; refresh seed/contract before evaluating and never share hidden expected results.

The simulation models only a limited operational domain, with four services and straightforward task contracts. It has not been tested against live foundation models or rated by human salon operators. The proof-of-work is a reproducible engineering demonstration, not a model ranking or a representation of any employer's actual evaluation protocol.
