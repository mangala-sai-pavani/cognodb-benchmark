"""
Robust benchmark runner.

Usage:
    python -m harness.run_benchmark --platform cognodb
    python -m harness.run_benchmark --platform falkordb
    python -m harness.run_benchmark --platform arangodb
    python -m harness.run_benchmark --platform neo4j_aura
    python -m harness.run_benchmark --platform surrealdb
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


# ============================================================
# CONFIGURATION
# ============================================================

DATASET_DIR = os.path.join(
    os.path.dirname(__file__),
    "..",
    "dataset",
)

RESULTS_DIR = os.path.join(
    os.path.dirname(__file__),
    "..",
    "results",
)

READ_ITERATIONS = 100
WARMUP_ITERATIONS = 10

MIXED_WORKLOAD_SECONDS = 30
MIXED_CONCURRENCY_LEVELS = [1, 10, 40]
MIXED_READ_WRITE_RATIO = 0.9

MAX_RETRIES = 3
RETRY_DELAY_SECONDS = 2

TRAVERSAL_HOPS = (1, 2, 3)


# ============================================================
# DATASET
# ============================================================

def load_dataset():
    node_ids = []
    edges = []

    nodes_file = os.path.join(
        DATASET_DIR,
        "pokec_nodes.csv",
    )

    edges_file = os.path.join(
        DATASET_DIR,
        "pokec_edges.csv",
    )

    with open(
        nodes_file,
        "r",
        newline="",
        encoding="utf-8",
    ) as f:

        reader = csv.DictReader(f)

        for row in reader:
            node_ids.append(int(row["node_id"]))

    with open(
        edges_file,
        "r",
        newline="",
        encoding="utf-8",
    ) as f:

        reader = csv.DictReader(f)

        for row in reader:
            edges.append(
                (
                    int(row["src"]),
                    int(row["dst"]),
                )
            )

    return node_ids, edges


# ============================================================
# STATISTICS
# ============================================================

def percentiles(latencies_ms):
    if not latencies_ms:
        return {
            "p50": None,
            "p95": None,
        }

    values = sorted(latencies_ms)

    p50 = statistics.median(values)

    p95_index = min(
        len(values) - 1,
        int(len(values) * 0.95),
    )

    return {
        "p50": p50,
        "p95": values[p95_index],
    }


# ============================================================
# ERROR DETECTION
# ============================================================

def is_transient_error(error):
    message = str(error).lower()

    transient_patterns = [
        "defunct connection",
        "connection reset",
        "connection closed",
        "broken pipe",
        "no data",
        "incomplete handshake",
        "couldn't connect",
        "connection refused",
        "connection aborted",
        "connection timed out",
        "timed out",
        "socket",
        "transport",
        "temporarily unavailable",
        "server disconnected",
        "connection lost",
    ]

    return any(
        pattern in message
        for pattern in transient_patterns
    )


# ============================================================
# RECONNECT
# ============================================================

def reconnect_adapter(adapter):
    print("      reconnecting...")

    try:
        adapter.close()
    except Exception:
        pass

    time.sleep(RETRY_DELAY_SECONDS)

    adapter.connect()

    print("      reconnected successfully")


# ============================================================
# SAFE DATABASE CALL
# ============================================================

def safe_call(adapter, function, *args):
    last_error = None

    for attempt in range(
        1,
        MAX_RETRIES + 1,
    ):

        try:
            value = function(*args)

            return True, value, None

        except Exception as error:

            last_error = error

            print(
                f"      operation failed "
                f"(attempt {attempt}/{MAX_RETRIES}): "
                f"{error}"
            )

            if not is_transient_error(error):
                break

            if attempt < MAX_RETRIES:

                try:
                    reconnect_adapter(adapter)

                except Exception as reconnect_error:

                    last_error = reconnect_error

                    print(
                        f"      reconnect failed: "
                        f"{reconnect_error}"
                    )

    return False, None, last_error


# ============================================================
# TIMED CALLS
# ============================================================

def timed_calls(
    adapter,
    function,
    args_list,
    warmup=WARMUP_ITERATIONS,
):
    failures = []
    latencies = []

    warmup_args = args_list[:warmup]
    measured_args = args_list[warmup:]

    # --------------------------------------------------------
    # WARMUP
    # --------------------------------------------------------

    for args in warmup_args:

        success, _, error = safe_call(
            adapter,
            function,
            *args,
        )

        if not success:

            failures.append(
                {
                    "phase": "warmup",
                    "args": list(args),
                    "error": str(error),
                }
            )

    # --------------------------------------------------------
    # MEASURED CALLS
    # --------------------------------------------------------

    for args in measured_args:

        start = time.perf_counter()

        success, _, error = safe_call(
            adapter,
            function,
            *args,
        )

        elapsed = (
            time.perf_counter() - start
        ) * 1000

        if success:

            latencies.append(elapsed)

        else:

            failures.append(
                {
                    "phase": "measurement",
                    "args": list(args),
                    "error": str(error),
                }
            )

    return latencies, failures


# ============================================================
# MIXED WORKLOAD
# ============================================================

def run_mixed_workload(
    adapter,
    node_ids,
    concurrency,
    duration_seconds,
):
    stop_at = (
        time.perf_counter()
        + duration_seconds
    )

    def worker():

        successful = 0
        failed = 0

        while time.perf_counter() < stop_at:

            node_id = random.choice(node_ids)

            if (
                random.random()
                < MIXED_READ_WRITE_RATIO
            ):

                success, _, _ = safe_call(
                    adapter,
                    adapter.mixed_read,
                    node_id,
                )

            else:

                success, _, _ = safe_call(
                    adapter,
                    adapter.mixed_write,
                    node_id,
                )

            if success:
                successful += 1
            else:
                failed += 1

        return successful, failed

    total_successful = 0
    total_failed = 0

    with ThreadPoolExecutor(
        max_workers=concurrency
    ) as executor:

        futures = [
            executor.submit(worker)
            for _ in range(concurrency)
        ]

        for future in as_completed(futures):

            successful, failed = future.result()

            total_successful += successful
            total_failed += failed

    return {
        "successful_ops": total_successful,
        "failed_ops": total_failed,
        "queries_per_second": (
            total_successful / duration_seconds
        ),
        "read_write_ratio": (
            MIXED_READ_WRITE_RATIO
        ),
    }


# ============================================================
# SAVE RESULT
# ============================================================

def save_result(result):
    os.makedirs(
        RESULTS_DIR,
        exist_ok=True,
    )

    output_file = os.path.join(
        RESULTS_DIR,
        f"{result['platform']}.json",
    )

    with open(
        output_file,
        "w",
        encoding="utf-8",
    ) as f:

        json.dump(
            result,
            f,
            indent=2,
        )

    print(
        f"Saved results: {output_file}"
    )


# ============================================================
# BENCHMARK ONE PLATFORM
# ============================================================

def benchmark_platform(adapter):

    node_ids, edges = load_dataset()

    random.seed(7)

    sample_size = min(
        READ_ITERATIONS + WARMUP_ITERATIONS,
        len(node_ids),
    )

    sample_start_nodes = random.sample(
        node_ids,
        sample_size,
    )

    lookup_ids = random.sample(
        node_ids,
        sample_size,
    )

    print()
    print("=" * 60)
    print(f"=== {adapter.name} ===")
    print("=" * 60)

    result = {
        "platform": adapter.name,
        "node_count": len(node_ids),
        "edge_count": len(edges),
        "failures": [],
        "status": "running",
    }

    connected = False

    try:

        # ====================================================
        # CONNECT
        # ====================================================

        print("Connecting...")

        adapter.connect()

        connected = True

        print("Connected.")

        # ====================================================
        # PREPARE
        # ====================================================

        print("Preparing database...")

        adapter.wipe()
        adapter.ensure_index()

        # ====================================================
        # LOAD NODES
        # ====================================================

        print("Loading nodes...")

        node_load_seconds = adapter.load_nodes(
            node_ids
        )

        # ====================================================
        # LOAD EDGES
        # ====================================================

        print("Loading edges...")

        edge_load_seconds = adapter.load_edges(
            edges
        )

        result["ingest"] = {
            "node_load_seconds": (
                node_load_seconds
            ),
            "edge_load_seconds": (
                edge_load_seconds
            ),
            "total_seconds": (
                node_load_seconds
                + edge_load_seconds
            ),
            "nodes_per_second": (
                len(node_ids)
                / node_load_seconds
                if node_load_seconds
                else None
            ),
            "edges_per_second": (
                len(edges)
                / edge_load_seconds
                if edge_load_seconds
                else None
            ),
        }

        # ====================================================
        # TRAVERSALS
        # ====================================================

        print(
            "Warming up + running traversals..."
        )

        result["traversals"] = {}

        for hops in TRAVERSAL_HOPS:

            print(
                f"  Running {hops}-hop traversal..."
            )

            args = [
                (node_id, hops)
                for node_id in sample_start_nodes
            ]

            latencies, failures = timed_calls(
                adapter,
                adapter.traversal_query,
                args,
            )

            traversal_result = percentiles(
                latencies
            )

            if failures:

                traversal_result[
                    "failed_operations"
                ] = len(failures)

                result["failures"].extend(
                    [
                        {
                            "operation": (
                                f"{hops}-hop traversal"
                            ),
                            **failure,
                        }
                        for failure in failures
                    ]
                )

            result["traversals"][
                f"{hops}_hop"
            ] = traversal_result

        # ====================================================
        # POINT LOOKUP
        # ====================================================

        print("Running point lookups...")

        lookup_args = [
            (node_id,)
            for node_id in lookup_ids
        ]

        latencies, failures = timed_calls(
            adapter,
            adapter.point_lookup,
            lookup_args,
        )

        lookup_result = percentiles(
            latencies
        )

        if failures:

            lookup_result[
                "failed_operations"
            ] = len(failures)

            result["failures"].extend(
                [
                    {
                        "operation": "point lookup",
                        **failure,
                    }
                    for failure in failures
                ]
            )

        result["point_lookup"] = lookup_result

        # ====================================================
        # AGGREGATION
        # ====================================================

        print("Running aggregation...")

        aggregation_args = [
            ()
            for _ in range(
                READ_ITERATIONS
                + WARMUP_ITERATIONS
            )
        ]

        latencies, failures = timed_calls(
            adapter,
            lambda: adapter.aggregation_query(),
            aggregation_args,
        )

        aggregation_result = percentiles(
            latencies
        )

        if failures:

            aggregation_result[
                "failed_operations"
            ] = len(failures)

            result["failures"].extend(
                [
                    {
                        "operation": "aggregation",
                        **failure,
                    }
                    for failure in failures
                ]
            )

        result["aggregation"] = (
            aggregation_result
        )

        # ====================================================
        # MIXED WORKLOAD
        # ====================================================

        print(
            "Running mixed read/write workload sweep..."
        )

        result["mixed_workload"] = {}

        for concurrency in MIXED_CONCURRENCY_LEVELS:

            print(
                f"  Concurrency {concurrency}..."
            )

            try:

                workload = run_mixed_workload(
                    adapter,
                    node_ids,
                    concurrency,
                    MIXED_WORKLOAD_SECONDS,
                )

                result["mixed_workload"][
                    f"concurrency_{concurrency}"
                ] = workload

            except Exception as error:

                print(
                    f"  Mixed workload failed: "
                    f"{error}"
                )

                result["mixed_workload"][
                    f"concurrency_{concurrency}"
                ] = {
                    "successful_ops": 0,
                    "failed_ops": None,
                    "queries_per_second": None,
                    "read_write_ratio": (
                        MIXED_READ_WRITE_RATIO
                    ),
                    "error": str(error),
                }

                result["failures"].append(
                    {
                        "operation": (
                            "mixed workload"
                        ),
                        "concurrency": concurrency,
                        "error": str(error),
                    }
                )

        # ====================================================
        # FOOTPRINT
        # ====================================================

        print("Collecting footprint...")

        try:

            result["footprint"] = (
                adapter.footprint()
            )

        except Exception as error:

            result["footprint"] = {
                "note": "failed",
                "error": str(error),
            }

        # ====================================================
        # FINAL STATUS
        # ====================================================

        if result["failures"]:

            result["status"] = (
                "completed_with_failures"
            )

        else:

            result["status"] = "completed"

    except Exception as error:

        print()
        print(
            f"!! {adapter.name} failed: {error}"
        )

        result["status"] = "failed"

        result["fatal_error"] = str(error)

        result["failures"].append(
            {
                "operation": (
                    "platform benchmark"
                ),
                "error": str(error),
            }
        )

    finally:

        # Always save whatever we managed to measure.
        save_result(result)

        if connected:

            print("Closing connection...")

            try:
                adapter.close()
            except Exception as error:
                print(
                    f"Warning while closing: "
                    f"{error}"
                )

    return result


# ============================================================
# MAIN
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description="Run CognoDB benchmark"
    )

    parser.add_argument(
        "--platform",
        help=(
            "Run one platform: "
            "cognodb, neo4j_aura, falkordb, "
            "arangodb, surrealdb"
        ),
    )

    parser.add_argument(
        "--all",
        action="store_true",
        help="Run every configured platform",
    )

    args = parser.parse_args()

    adapters = get_all_adapters()

    if args.platform:

        adapters = [
            adapter
            for adapter in adapters
            if adapter.name == args.platform
        ]

        if not adapters:

            raise SystemExit(
                f"No adapter named "
                f"'{args.platform}'"
            )

    print()
    print("=" * 60)
    print("COGNODB BENCHMARK")
    print("=" * 60)

    results = []

    for adapter in tqdm(
        adapters,
        desc="platforms",
    ):

        try:

            result = benchmark_platform(
                adapter
            )

            results.append(result)

        except KeyboardInterrupt:

            print()
            print(
                "Benchmark interrupted."
            )

            raise

        except Exception as error:

            print()
            print(
                f"Unexpected failure for "
                f"{adapter.name}: {error}"
            )

            results.append(
                {
                    "platform": adapter.name,
                    "status": "failed",
                    "failures": [
                        {
                            "operation": "runner",
                            "error": str(error),
                        }
                    ],
                }
            )

    # ========================================================
    # SUMMARY
    # ========================================================

    print()
    print("=" * 60)
    print("BENCHMARK SUMMARY")
    print("=" * 60)

    for result in results:

        platform = result.get(
            "platform",
            "unknown",
        )

        status = result.get(
            "status",
            "unknown",
        )

        failure_count = len(
            result.get(
                "failures",
                [],
            )
        )

        print(
            f"{platform}: "
            f"{status} "
            f"({failure_count} failures)"
        )

    print("=" * 60)


if __name__ == "__main__":
    main()