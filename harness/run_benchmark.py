"""
Single entry point: loads the dataset into every configured platform, runs
every required workload from spec section 5.2, and writes one JSON file per
platform into results/. Re-run analysis/generate_report.py afterward to
turn results/*.json into the README tables + charts.

Usage:
    python -m harness.run_benchmark --platform cognodb
    python -m harness.run_benchmark --all
"""
import argparse
import csv
import json
import os
import random
import statistics
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from tqdm import tqdm

from .platforms import get_all_adapters

DATASET_DIR = os.path.join(os.path.dirname(__file__), "..", "dataset")
RESULTS_DIR = os.path.join(os.path.dirname(__file__), "..", "results")
READ_ITERATIONS = 100          # per hop-depth / lookup type, after warm-up
WARMUP_ITERATIONS = 10
MIXED_WORKLOAD_SECONDS = 30
MIXED_CONCURRENCY_LEVELS = [1, 10, 40]
MIXED_READ_WRITE_RATIO = 0.9   # 90% reads, 10% writes


def load_dataset():
    node_ids = []
    with open(os.path.join(DATASET_DIR, "pokec_nodes.csv")) as f:
        for row in csv.DictReader(f):
            node_ids.append(int(row["node_id"]))
    edges = []
    with open(os.path.join(DATASET_DIR, "pokec_edges.csv")) as f:
        for row in csv.DictReader(f):
            edges.append((int(row["src"]), int(row["dst"])))
    return node_ids, edges


def percentiles(latencies_ms):
    if not latencies_ms:
        return {"p50": None, "p95": None}
    s = sorted(latencies_ms)
    return {
        "p50": statistics.median(s),
        "p95": s[min(len(s) - 1, int(len(s) * 0.95))],
    }


def timed_calls(fn, args_iter, warmup=WARMUP_ITERATIONS):
    args_list = list(args_iter)
    for a in args_list[:warmup]:
        fn(*a)
    latencies = []
    for a in args_list[warmup:]:
        start = time.perf_counter()
        fn(*a)
        latencies.append((time.perf_counter() - start) * 1000)
    return latencies


def run_mixed_workload(adapter, node_ids, concurrency, duration_s):
    stop_at = time.perf_counter() + duration_s
    counters = {"ops": 0}

    def worker():
        local_ops = 0
        while time.perf_counter() < stop_at:
            nid = random.choice(node_ids)
            if random.random() < MIXED_READ_WRITE_RATIO:
                adapter.mixed_read(nid)
            else:
                adapter.mixed_write(nid)
            local_ops += 1
        return local_ops

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(worker) for _ in range(concurrency)]
        for fut in as_completed(futures):
            counters["ops"] += fut.result()

    return counters["ops"] / duration_s  # queries/sec


def benchmark_platform(adapter):
    node_ids, edges = load_dataset()
    random.seed(7)
    sample_start_nodes = random.sample(node_ids, k=min(READ_ITERATIONS + WARMUP_ITERATIONS, len(node_ids)))
    lookup_ids = random.sample(node_ids, k=min(READ_ITERATIONS + WARMUP_ITERATIONS, len(node_ids)))

    print(f"\n=== {adapter.name} ===")
    result = {"platform": adapter.name, "node_count": len(node_ids), "edge_count": len(edges)}

    adapter.connect()
    adapter.wipe()
    adapter.ensure_index()

    print("Loading nodes...")
    node_load_s = adapter.load_nodes(node_ids)
    print("Loading edges...")
    edge_load_s = adapter.load_edges(edges)
    result["ingest"] = {
        "node_load_seconds": node_load_s,
        "edge_load_seconds": edge_load_s,
        "total_seconds": node_load_s + edge_load_s,
        "nodes_per_second": len(node_ids) / node_load_s if node_load_s else None,
        "edges_per_second": len(edges) / edge_load_s if edge_load_s else None,
    }

    print("Warming up + running traversals...")
    result["traversals"] = {}
    for hops in (1, 2, 3):
        args = [(nid, hops) for nid in sample_start_nodes]
        latencies = timed_calls(adapter.traversal_query, args)
        result["traversals"][f"{hops}_hop"] = percentiles(latencies)

    print("Running point lookups...")
    args = [(nid,) for nid in lookup_ids]
    latencies = timed_calls(adapter.point_lookup, args)
    result["point_lookup"] = percentiles(latencies)

    print("Running aggregation...")
    latencies = timed_calls(lambda: adapter.aggregation_query(), [() for _ in range(WARMUP_ITERATIONS + READ_ITERATIONS)])
    result["aggregation"] = percentiles(latencies)

    print("Running mixed read/write workload sweep...")
    result["mixed_workload"] = {}
    for c in MIXED_CONCURRENCY_LEVELS:
        qps = run_mixed_workload(adapter, node_ids, c, MIXED_WORKLOAD_SECONDS)
        result["mixed_workload"][f"concurrency_{c}"] = {
            "queries_per_second": qps,
            "read_write_ratio": MIXED_READ_WRITE_RATIO,
        }

    result["footprint"] = adapter.footprint()
    adapter.close()

    os.makedirs(RESULTS_DIR, exist_ok=True)
    out_path = os.path.join(RESULTS_DIR, f"{adapter.name}.json")
    with open(out_path, "w") as f:
        json.dump(result, f, indent=2)
    print(f"Wrote {out_path}")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--platform", help="Run a single platform by name (e.g. cognodb)")
    parser.add_argument("--all", action="store_true", help="Run every configured platform")
    args = parser.parse_args()

    adapters = get_all_adapters()
    if args.platform:
        adapters = [a for a in adapters if a.name == args.platform]
        if not adapters:
            raise SystemExit(f"No adapter named {args.platform}")

    for adapter in tqdm(adapters, desc="platforms"):
        try:
            benchmark_platform(adapter)
        except Exception as e:
            print(f"!! {adapter.name} failed: {e}")
            print("Record this failure honestly in the README caveats section.")
