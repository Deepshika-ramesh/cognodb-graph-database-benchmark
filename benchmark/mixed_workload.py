import json
import os
import random
import statistics
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase


# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent

RESULTS_DIR = PROJECT_ROOT / "results"
RESULT_FILE = RESULTS_DIR / "cognodb_mixed_workload.json"

load_dotenv(PROJECT_ROOT / ".env")

URI = os.getenv("COGNODB_URI")
USERNAME = os.getenv("COGNODB_USERNAME")
PASSWORD = os.getenv("COGNODB_PASSWORD")

RANDOM_SEED = 42

# Concurrency levels required by the assignment.
CONCURRENCY_LEVELS = [1, 10, 40]

# 80% reads / 20% writes.
READ_RATIO = 0.80
WRITE_RATIO = 0.20

# Operations performed by each concurrency level.
OPERATIONS_PER_CLIENT = 50

# Warm-up operations are deliberately small because the
# CognoDB free tier is a very small instance.
WARMUP_OPERATIONS = 10


# ---------------------------------------------------------
# Validation
# ---------------------------------------------------------

if not URI:
    raise RuntimeError("COGNODB_URI is not set")

if not USERNAME:
    raise RuntimeError("COGNODB_USERNAME is not set")

if not PASSWORD:
    raise RuntimeError("COGNODB_PASSWORD is not set")


# ---------------------------------------------------------
# Queries
# ---------------------------------------------------------

READ_QUERY = """
MATCH (p:Person {id: $node_id})
RETURN p.id AS id
"""

WRITE_QUERY = """
MATCH (source:Person {id: $source_id})
MATCH (target:Person {id: $target_id})
CREATE (source)-[:BENCHMARK_WRITE]->(target)
RETURN count(*) AS created
"""


# ---------------------------------------------------------
# Dataset helpers
# ---------------------------------------------------------

def load_node_ids():

    data_file = (
        PROJECT_ROOT
        / "data"
        / "edges.csv"
    )

    if not data_file.exists():
        raise FileNotFoundError(
            f"Dataset not found: {data_file}"
        )

    import csv

    node_ids = set()

    with open(
        data_file,
        "r",
        encoding="utf-8",
        newline=""
    ) as file:

        reader = csv.DictReader(file)

        for row in reader:

            node_ids.add(
                int(row["source"])
            )

            node_ids.add(
                int(row["target"])
            )

    node_ids = sorted(node_ids)

    if len(node_ids) < 2:
        raise RuntimeError(
            "Dataset does not contain enough nodes."
        )

    return node_ids


# ---------------------------------------------------------
# Single operation
# ---------------------------------------------------------

def execute_operation(
    driver,
    node_ids,
    operation_type,
    rng_seed
):

    rng = random.Random(rng_seed)

    start = time.perf_counter()

    success = False

    error_message = None

    try:

        with driver.session() as session:

            if operation_type == "read":

                node_id = rng.choice(
                    node_ids
                )

                result = session.run(
                    READ_QUERY,
                    node_id=node_id
                )

                result.single()

            else:

                source_id = rng.choice(
                    node_ids
                )

                target_id = rng.choice(
                    node_ids
                )

                result = session.run(
                    WRITE_QUERY,
                    source_id=source_id,
                    target_id=target_id
                )

                result.single()

            success = True

    except Exception as exc:

        error_message = (
            f"{type(exc).__name__}: {exc}"
        )

    elapsed = (
        time.perf_counter()
        - start
    )

    return {
        "operation": operation_type,
        "latency_ms": elapsed * 1000,
        "success": success,
        "error": error_message
    }


# ---------------------------------------------------------
# Warm-up
# ---------------------------------------------------------

def warm_up(driver, node_ids):

    print(
        f"Warm-up: "
        f"{WARMUP_OPERATIONS} operations..."
    )

    rng = random.Random(
        RANDOM_SEED
    )

    for _ in range(
        WARMUP_OPERATIONS
    ):

        operation_type = (
            "read"
            if rng.random() < READ_RATIO
            else "write"
        )

        execute_operation(
            driver,
            node_ids,
            operation_type,
            rng.randint(
                0,
                1_000_000_000
            )
        )

    print("Warm-up complete.")


# ---------------------------------------------------------
# Run concurrency level
# ---------------------------------------------------------

def run_concurrency_level(
    driver,
    node_ids,
    concurrency
):

    print()
    print("-" * 60)

    print(
        f"Testing concurrency: "
        f"{concurrency} clients"
    )

    total_operations = (
        concurrency
        * OPERATIONS_PER_CLIENT
    )

    expected_reads = round(
        total_operations
        * READ_RATIO
    )

    expected_writes = (
        total_operations
        - expected_reads
    )

    print(
        f"Total operations: "
        f"{total_operations}"
    )

    print(
        f"Target mix: "
        f"{READ_RATIO * 100:.0f}% read / "
        f"{WRITE_RATIO * 100:.0f}% write"
    )

    print(
        f"Expected reads: "
        f"{expected_reads}"
    )

    print(
        f"Expected writes: "
        f"{expected_writes}"
    )

    # -----------------------------------------------------
    # Prepare deterministic operation list
    # -----------------------------------------------------

    rng = random.Random(
        RANDOM_SEED + concurrency
    )

    operations = []

    for _ in range(total_operations):

        operation_type = (
            "read"
            if rng.random() < READ_RATIO
            else "write"
        )

        operations.append(
            operation_type
        )

    # -----------------------------------------------------
    # Execute concurrently
    # -----------------------------------------------------

    start = time.perf_counter()

    results = []

    with ThreadPoolExecutor(
        max_workers=concurrency
    ) as executor:

        futures = []

        for index, operation_type in enumerate(
            operations
        ):

            futures.append(
                executor.submit(
                    execute_operation,
                    driver,
                    node_ids,
                    operation_type,
                    (
                        RANDOM_SEED
                        + concurrency
                        + index
                    )
                )
            )

        for future in as_completed(
            futures
        ):

            results.append(
                future.result()
            )

    elapsed = (
        time.perf_counter()
        - start
    )

    # -----------------------------------------------------
    # Statistics
    # -----------------------------------------------------

    successful = [
        result
        for result in results
        if result["success"]
    ]

    failed = [
        result
        for result in results
        if not result["success"]
    ]

    successful_latencies = [
        result["latency_ms"]
        for result in successful
    ]

    read_results = [
        result
        for result in successful
        if result["operation"] == "read"
    ]

    write_results = [
        result
        for result in successful
        if result["operation"] == "write"
    ]

    actual_reads = sum(
        1
        for result in results
        if result["operation"] == "read"
    )

    actual_writes = sum(
        1
        for result in results
        if result["operation"] == "write"
    )

    throughput = (
        len(successful) / elapsed
        if elapsed > 0
        else 0
    )

    read_throughput = (
        len(read_results) / elapsed
        if elapsed > 0
        else 0
    )

    write_throughput = (
        len(write_results) / elapsed
        if elapsed > 0
        else 0
    )

    result = {
        "concurrency": concurrency,

        "operations": {
            "requested": total_operations,
            "completed": len(successful),
            "failed": len(failed),
            "reads": actual_reads,
            "writes": actual_writes
        },

        "duration_seconds": round(
            elapsed,
            4
        ),

        "throughput": {
            "successful_operations_per_second":
                round(
                    throughput,
                    4
                ),

            "read_operations_per_second":
                round(
                    read_throughput,
                    4
                ),

            "write_operations_per_second":
                round(
                    write_throughput,
                    4
                )
        },

        "latency_ms": {},

        "errors": [
            result["error"]
            for result in failed[:10]
        ]
    }

    if successful_latencies:

        result["latency_ms"] = {
            "mean": round(
                statistics.mean(
                    successful_latencies
                ),
                4
            ),

            "min": round(
                min(
                    successful_latencies
                ),
                4
            ),

            "max": round(
                max(
                    successful_latencies
                ),
                4
            )
        }

    print()
    print(
        f"Completed: "
        f"{len(successful)}/"
        f"{total_operations}"
    )

    print(
        f"Failed: "
        f"{len(failed)}"
    )

    print(
        f"Actual mix: "
        f"{actual_reads} reads / "
        f"{actual_writes} writes"
    )

    print(
        f"Duration: "
        f"{elapsed:.4f} sec"
    )

    print(
        f"Throughput: "
        f"{throughput:.4f} successful ops/sec"
    )

    if successful_latencies:

        print(
            f"Mean latency: "
            f"{statistics.mean(successful_latencies):.4f} ms"
        )

        print(
            f"Min latency: "
            f"{min(successful_latencies):.4f} ms"
        )

        print(
            f"Max latency: "
            f"{max(successful_latencies):.4f} ms"
        )

    if failed:

        print()
        print("First errors:")

        for error in result["errors"]:
            print(
                f"  {error}"
            )

    return result


# ---------------------------------------------------------
# Cleanup benchmark writes
# ---------------------------------------------------------

def cleanup_benchmark_writes(driver):

    print()
    print("Cleaning up benchmark writes...")

    query = """
    MATCH ()-[r:BENCHMARK_WRITE]->()
    DELETE r
    """

    try:

        with driver.session() as session:

            result = session.run(
                query
            )

            result.consume()

        print(
            "Benchmark writes cleaned up."
        )

    except Exception as exc:

        print(
            "WARNING: Could not clean up "
            "benchmark writes."
        )

        print(
            f"Reason: {type(exc).__name__}: {exc}"
        )


# ---------------------------------------------------------
# Main
# ---------------------------------------------------------

def main():

    print("=" * 60)
    print("CognoDB Mixed Read/Write Benchmark")
    print("=" * 60)

    print()
    print("Configuration:")

    print(
        f"  Random seed:        "
        f"{RANDOM_SEED}"
    )

    print(
        f"  Concurrency levels: "
        f"{CONCURRENCY_LEVELS}"
    )

    print(
        f"  Operations/client:  "
        f"{OPERATIONS_PER_CLIENT}"
    )

    print(
        f"  Read ratio:         "
        f"{READ_RATIO * 100:.0f}%"
    )

    print(
        f"  Write ratio:        "
        f"{WRITE_RATIO * 100:.0f}%"
    )

    # -----------------------------------------------------
    # Load IDs locally
    # -----------------------------------------------------

    print()
    print("Loading benchmark node IDs...")

    node_ids = load_node_ids()

    print(
        f"Loaded {len(node_ids):,} node IDs."
    )

    # -----------------------------------------------------
    # Connect
    # -----------------------------------------------------

    driver = GraphDatabase.driver(
        URI,
        auth=(USERNAME, PASSWORD)
    )

    try:

        print()
        print("Checking connectivity...")

        driver.verify_connectivity()

        print(
            "Connected to CognoDB successfully."
        )

        # -------------------------------------------------
        # Warm-up
        # -------------------------------------------------

        warm_up(
            driver,
            node_ids
        )

        # -------------------------------------------------
        # Concurrency tests
        # -------------------------------------------------

        benchmark_results = []

        for concurrency in CONCURRENCY_LEVELS:

            result = run_concurrency_level(
                driver,
                node_ids,
                concurrency
            )

            benchmark_results.append(
                result
            )

        # -------------------------------------------------
        # Cleanup
        # -------------------------------------------------

        cleanup_benchmark_writes(
            driver
        )

        # -------------------------------------------------
        # Save
        # -------------------------------------------------

        results = {

            "database": "CognoDB",

            "benchmark": (
                "concurrent_read_write"
            ),

            "configuration": {

                "random_seed":
                    RANDOM_SEED,

                "concurrency_levels":
                    CONCURRENCY_LEVELS,

                "operations_per_client":
                    OPERATIONS_PER_CLIENT,

                "read_ratio":
                    READ_RATIO,

                "write_ratio":
                    WRITE_RATIO,

                "warmup_operations":
                    WARMUP_OPERATIONS
            },

            "methodology": {

                "read_operation": (
                    "Indexed point lookup "
                    "by Person.id"
                ),

                "write_operation": (
                    "Create temporary "
                    "BENCHMARK_WRITE "
                    "relationship"
                ),

                "measurement": (
                    "Client-observed wall-clock "
                    "time using "
                    "time.perf_counter()"
                ),

                "throughput_definition": (
                    "Successful operations "
                    "divided by total elapsed "
                    "wall-clock time"
                )
            },

            "results":
                benchmark_results
        }

        RESULTS_DIR.mkdir(
            exist_ok=True
        )

        with open(
            RESULT_FILE,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                results,
                file,
                indent=2
            )

        # -------------------------------------------------
        # Summary
        # -------------------------------------------------

        print()
        print("=" * 60)
        print("MIXED WORKLOAD RESULTS")
        print("=" * 60)

        for result in benchmark_results:

            print(
                f"{result['concurrency']} clients: "
                f"{result['throughput']['successful_operations_per_second']:.4f} "
                f"successful ops/sec"
            )

        print()
        print(
            f"Results saved to: {RESULT_FILE}"
        )

    finally:

        driver.close()


if __name__ == "__main__":
    main()