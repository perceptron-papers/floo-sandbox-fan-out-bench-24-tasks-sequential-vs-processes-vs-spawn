# Floo sandbox fan-out bench: 24 tasks, sequential vs processes vs spawn

Runs 24 digest-verified tasks three ways on Floo sandboxes: sequential blocking exec, 24 processes in one sandbox, fan-out across 24 sandboxes. Prints wall time, per-task latency, correctness, observed cost.

The code behind the Perceptron Papers paper [Floo sandbox fan-out bench: 24 tasks, sequential vs processes vs spawn](https://perceptronpapers.com/posts/floo-sandbox-fan-out-bench-24-tasks-sequential-vs-processes-vs-spawn), published here automatically when an editor approved the submission. What is in this repo is the validated tree from the submitted archive, not the raw archive: the exact files the desk's validation extracted, scanned and hashed.

- Article: https://perceptronpapers.com/posts/floo-sandbox-fan-out-bench-24-tasks-sequential-vs-processes-vs-spawn
- Runs on: Floo sandboxes via the floo CLI, Python 3.13
- Perceptron submission 4baf005b-b210-4ff9-9bcc-9ceb48e2d634 (marker line: repo publishing checks for it, do not remove)

## Validation

Archive code.zip, sha256 7cc317a3dae70eb8..., validated 2026-12-17T02:13:01.986Z. 4 files in the validated tree.

- extract: passed. 4 files extracted under the size and path guards; 0 entries excluded.
- secret scan: passed. No known secret patterns or secret-bearing filenames in the extracted files.
- structure: passed. No package.json at the archive root.
- build smoke: skipped. Submitted code is never executed in the web service. Install, build and run checks belong to a sandbox runner, which is not wired in yet.

## Run it

See the files at the root of this repo and the paper for how the code runs.
