# Spawn vs blocking exec, fan-out run record

Run: Dec 16, 2026, evening ET (started about 9:12pm ET). Org verified before any create: `floo --json orgs list` showed slug `floo-org` current. App `perceptron-fanout-20261216` (created by first probe create; that first create took 16.7s including app creation, excluded from arm timings). Size small (1 vCPU, 512 MiB) in every arm. Python 3.13.18 inside the sandbox, `os.cpu_count()` 1. Zero model calls. Driver: `fanout_run.py` in this folder, raw output `results.json`.

## Setup

24 independent tasks, identical code in every arm. Each task aggregates 3,000 deterministic synthetic records, then runs 2,500,000 chained SHA-256 rounds seeded by the task index and aggregate. Output is a 24-hex-char digest, verified against locally computed expected values. Arm wall time starts at the first sandbox create and ends when the last task result is back. Cost capture and termination sit outside the wall.

Probe before the run (2 sandboxes, both terminated): single create 0.74s after app creation, first exec 0.71s, one task internal 1.43s, exec wall 1.97s.

## Results

| Arm | Wall | Correct | Per-task client median | Per-task internal median |
|---|---|---|---|---|
| A: sequential blocking exec, 1 sandbox | 38.948s | 24/24 | 1.598s (max 1.906s) | 1.007s |
| B: 24 processes, 1 sandbox | 29.531s | 24/24 | 27.617s internal (max 27.801s) | 27.617s |
| C: fan-out, 24 sandboxes | 8.049s | 24/24 | 7.442s create+exec (max 8.036s) | 1.695s |

Ratios: sequential / fan-out 4.84x. Parallel-one / fan-out 3.67x. Sequential / parallel-one 1.32x.

Arm detail:
- A: create 0.616s. Per-exec client 1.42s to 1.91s against internal 0.85s to 1.29s, so each blocking exec carries roughly 0.6s of round-trip overhead on a warm sandbox.
- B: create 0.695s, single exec 28.836s, in-sandbox wall 28.148s. 24 processes on 1 vCPU finish barely ahead of sequential; the gain is the 23 saved exec round trips, not CPU parallelism.
- C: create median 2.689s (max 3.147s) under 24-way concurrency, against 0.62s to 0.70s for a single create. Exec median 4.715s (max 5.842s), internal task median 1.695s against 1.007s in arm A. Spawn and exec queueing under concurrency eats most of the theoretical 24x; the realized win is 4.84x.

## Cost

Not attributable per run. The sandbox listing exposes `cost_usd`; it read 0.0 for all 26 arm sandboxes at capture, taken after the last result and before termination. No per-run billed figure is claimed in the article.

## Cleanup

All 26 arm sandboxes and both probe sandboxes terminated. Final `floo sandboxes list --app perceptron-fanout-20261216` returned an empty list. Nothing was created outside floo-org.

## Verdict

Favorable to Floo, publish. Fan-out is the fastest arm at equal correctness, 4.84x over sequential blocking exec. The honest debit runs in the same numbers: concurrent create and exec latency inflates roughly 4x and 3x against single-call latency, and per-task internal time rises from 1.01s to 1.70s median under fan-out.
