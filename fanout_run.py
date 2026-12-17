"""Spawn vs blocking exec: 24 independent tasks, three arms, Floo sandboxes.

Arm A: one small sandbox, 24 sequential blocking exec calls.
Arm B: one small sandbox, one exec running 24 worker processes.
Arm C: 24 small sandboxes created and exec'd concurrently (spawn fan-out).

Every arm runs the identical task code. Arm wall time starts at the first
sandbox create and ends when the last task result is back. Digests are
verified against locally computed expected values. Sandboxes are tagged,
their platform-reported cost_usd is captured before termination, and every
sandbox created here is terminated.

Requires the floo CLI on PATH, authenticated, with the intended org active.
Zero model calls.
"""
import concurrent.futures
import hashlib
import json
import statistics
import subprocess
import time

APP = "perceptron-fanout-20261216"
N_TASKS = 24
HASH_ROUNDS = 2_500_000
ROWS = 3_000
TAG = "run=fanout-20261216"

TASK_SRC = '''
import hashlib, json, sys, time

def task(i):
    t0 = time.time()
    total = sum((i * 1000003 + r * 7919) % 10007 for r in range(ROWS))
    h = hashlib.sha256(f"fanout-{i}-{total}".encode()).digest()
    for _ in range(HASH_ROUNDS):
        h = hashlib.sha256(h).digest()
    return {"task": i, "rows": ROWS, "total": total,
            "digest": h.hex()[:24], "seconds": round(time.time() - t0, 3)}
'''.replace("ROWS", str(ROWS)).replace("HASH_ROUNDS", str(HASH_ROUNDS))

SINGLE_SRC = TASK_SRC + "\nprint(json.dumps(task(int(sys.argv[1]))))\n"

PARALLEL_SRC = TASK_SRC + '''
import multiprocessing as mp
if __name__ == "__main__":
    t0 = time.time()
    with mp.Pool(24) as pool:
        results = pool.map(task, range(24))
    print(json.dumps({"wall_seconds": round(time.time() - t0, 3),
                      "results": results}))
'''


def expected(i):
    total = sum((i * 1000003 + r * 7919) % 10007 for r in range(ROWS))
    h = hashlib.sha256(f"fanout-{i}-{total}".encode()).digest()
    for _ in range(HASH_ROUNDS):
        h = hashlib.sha256(h).digest()
    return {"task": i, "rows": ROWS, "total": total, "digest": h.hex()[:24]}


def floo(*args):
    t0 = time.time()
    p = subprocess.run(["floo", "--json", *args],
                       capture_output=True, text=True, timeout=600)
    seconds = time.time() - t0
    out = json.loads(p.stdout)
    if p.returncode != 0 or not out.get("success"):
        raise RuntimeError(f"floo {' '.join(args[:3])} failed: {p.stdout[:500]} {p.stderr[:200]}")
    return out["data"], seconds


def create(arm):
    data, seconds = floo("sandboxes", "create", "--app", APP, "--size", "small",
                         "--timeout", "900", "--tag", TAG, "--tag", f"arm={arm}")
    return data["id"], seconds


def exec_task(sb, i):
    data, seconds = floo("sandboxes", "exec", sb, "--",
                         "python3", "-c", SINGLE_SRC, str(i))
    assert data["exit_code"] == 0, data
    return json.loads(data["stdout"]), seconds


def capture_costs(ids):
    data, _ = floo("sandboxes", "list", "--app", APP)
    by_id = {s["id"]: s for s in data["sandboxes"]}
    return {i: {"cost_usd": by_id[i]["cost_usd"], "state": by_id[i]["state"],
                "size": by_id[i]["size"], "vcpus": by_id[i]["vcpus"],
                "memory_mib": by_id[i]["memory_mib"]}
            for i in ids if i in by_id}


def terminate(sb):
    floo("sandboxes", "terminate", "--yes-i-know-this-destroys-data", sb)


def summarize(name, wall, per_task_client, results, exp, costs, extra=None):
    ok = all({k: r[k] for k in ("task", "rows", "total", "digest")} == exp[r["task"]]
             for r in results) and len(results) == N_TASKS
    internal = [r["seconds"] for r in results]
    arm = {
        "arm": name,
        "wall_seconds": round(wall, 3),
        "tasks": len(results),
        "correct": sum(1 for r in results
                       if {k: r[k] for k in ("task", "rows", "total", "digest")} == exp[r["task"]]),
        "all_correct": ok,
        "per_task_client_seconds": [round(x, 3) for x in per_task_client],
        "per_task_client_median": round(statistics.median(per_task_client), 3),
        "per_task_client_max": round(max(per_task_client), 3),
        "per_task_internal_seconds": internal,
        "per_task_internal_median": round(statistics.median(internal), 3),
        "results": sorted(results, key=lambda r: r["task"]),
        "sandboxes": costs,
        "observed_cost_usd_total": sum(c["cost_usd"] for c in costs.values()),
    }
    if extra:
        arm.update(extra)
    print(json.dumps({k: arm[k] for k in
                      ("arm", "wall_seconds", "correct", "all_correct",
                       "per_task_client_median", "per_task_client_max",
                       "per_task_internal_median", "observed_cost_usd_total")}),
          flush=True)
    return arm


def main():
    exp = {i: expected(i) for i in range(N_TASKS)}
    out = {"app": APP, "n_tasks": N_TASKS, "hash_rounds": HASH_ROUNDS,
           "rows_per_task": ROWS, "size": "small (1 vCPU, 512 MiB)",
           "started_at_unix": time.time(), "arms": []}

    # Arm A: sequential blocking exec, one sandbox.
    t0 = time.time()
    sb, create_s = create("a-sequential")
    try:
        results, client = [], []
        for i in range(N_TASKS):
            r, s = exec_task(sb, i)
            results.append(r)
            client.append(s)
        wall = time.time() - t0
        costs = capture_costs([sb])
    finally:
        terminate(sb)
    out["arms"].append(summarize("a-sequential-blocking", wall, client,
                                 results, exp, costs,
                                 {"create_seconds": round(create_s, 3)}))

    # Arm B: 24 worker processes inside one sandbox.
    t0 = time.time()
    sb, create_s = create("b-parallel-one")
    try:
        data, exec_s = floo("sandboxes", "exec", sb, "--",
                            "python3", "-c", PARALLEL_SRC)
        assert data["exit_code"] == 0, data
        payload = json.loads(data["stdout"])
        wall = time.time() - t0
        costs = capture_costs([sb])
    finally:
        terminate(sb)
    out["arms"].append(summarize(
        "b-parallel-one-sandbox", wall,
        [r["seconds"] for r in payload["results"]],
        payload["results"], exp, costs,
        {"create_seconds": round(create_s, 3),
         "exec_seconds": round(exec_s, 3),
         "in_sandbox_wall_seconds": payload["wall_seconds"]}))

    # Arm C: fan-out across 24 sandboxes, concurrent create + exec.
    created = []

    def spawn(i):
        s0 = time.time()
        sb, create_s = create("c-fanout")
        created.append(sb)
        r, exec_s = exec_task(sb, i)
        return r, time.time() - s0, create_s, exec_s

    t0 = time.time()
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=N_TASKS) as pool:
            done = list(pool.map(spawn, range(N_TASKS)))
        wall = time.time() - t0
        costs = capture_costs(created)
    finally:
        with concurrent.futures.ThreadPoolExecutor(max_workers=N_TASKS) as pool:
            list(pool.map(terminate, created))
    out["arms"].append(summarize(
        "c-fanout-24-sandboxes", wall, [d[1] for d in done],
        [d[0] for d in done], exp, costs,
        {"create_seconds_median": round(statistics.median([d[2] for d in done]), 3),
         "create_seconds_max": round(max(d[2] for d in done), 3),
         "exec_seconds_median": round(statistics.median([d[3] for d in done]), 3),
         "exec_seconds_max": round(max(d[3] for d in done), 3)}))

    a, b, c = (arm["wall_seconds"] for arm in out["arms"])
    out["ratios"] = {"sequential_over_fanout": round(a / c, 2),
                     "parallel_one_over_fanout": round(b / c, 2),
                     "sequential_over_parallel_one": round(a / b, 2)}
    print(json.dumps(out["ratios"]), flush=True)
    with open("results.json", "w") as f:
        json.dump(out, f, indent=1)
    print("DONE results.json")


if __name__ == "__main__":
    main()
