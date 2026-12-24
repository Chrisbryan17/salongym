# Architecture and invariants

```
User/agent → HTTP action schema → atomic SQLite transition
                                      ↓
                       ordered event + materialized state
                                      ↓
                  separate trusted evaluator (pure Python)
                    ├ source-bound replay and event hashes
                    ├ entity / inventory / ledger invariants
                    └ task contract (requested effects only)
```

Plan generator is seeded and produces explicit event instructions for 30 days (January 1–30, 2027). There are 4 staff, four service types, 3 inventory products, and 64 invented customer IDs. Deposits are liabilities until completion or no-show; cancellation returns deposits. Staff qualification, shift bounds, schedule overlap, stock and money conservation are enforced. Payroll is a deliberately simplified service-business expense, not a labor-law implementation. Amounts use integer USD cents. No taxes, tipping, tax jurisdiction, or real bank balances are modeled; opening stock is baseline capital, so inventory movement is recorded relative to opening. UI displays cumulative cash activity rather than a real bank account.

## Transaction contract
SQLite transaction acquires a write lock, confirms the exact request ID, checks expected version, validates the operation, appends a hash-bound event, and updates state atomically. The request ID is unique; an identical retry returns its original receipt without repeating the mutation. An attempt that fails before commit never changes state or sequence. The event digest is canonical JSON SHA-256 over sequence, request ID, operation, args, previous digest and resulting state digest. Hashes detect changes when the trusted prefix or expected result is held separately; they are not signatures or remote attestation.

## Independence
The evaluator's `audit.py` never imports the simulator's state-transition implementation or catalog constants. It maintains its own model of valid operations, reference data, monetary and inventory postings. Each event is replayed into independent entities, state hash checked against the recorded commitment, and final state and postings compared. Further invariants compare deposit liability against open bookings, inventory value against unit stock, revenue and wage accounts against services and payroll, integer cents, and balanced operations.

The trusted evaluator also binds the original event prefix and seed and requires exactly the task's declared operations. The simple 80-task development suite intentionally forbids unrelated operations; multi-step tasks specify ordering. It does not claim universal equivalence of all valid approaches. An independent task writer can create different contracts and use the same audit engine.

## Evidence breakdown
Reference, no-op, ten mutation classes (state stock, ledger cent, clock, catalog, customer, chain, prefix, version, tip, early state hash), valid off-task action, valid extra action for each of 80 variants. Some state mutations are re-signed with altered final commitment; the independent replay still detects incorrect state. There are also three complete month simulations, three exact replay comparisons, request collision, stale version, rollback, shift and stock negatives, restart and concurrent version-race checks. The HTTP harness confirms private grading routes are absent and runs a reference compound task over actual tool calls.
