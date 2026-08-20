import json
import random
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from neo4j import GraphDatabase


# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = PROJECT_ROOT / "data" / "edges.csv"

RESULTS_DIR = PROJECT_ROOT / "results"
RESULT_FILE = RESULTS_DIR / "neo4j_mixed_workload.json"

URI = "bolt://127.0.0.1:7687"
USERNAME = "neo4j"
PASSWORD = "BenchmarkNeo4j2026"

RANDOM_SEED = 42

CONCURRENCY_LEVELS = [1, 10, 40]
OPERATIONS_PER_CLIENT = 50

READ_RATIO = 0.80
WRITE_RATIO = 0.20

WARMUP_OPERATIONS = 10


# ---------------------------------------------------------
# Dataset helpers
# ---------------------------------------------------------

def load_node_ids():
    """
    Load node IDs from the benchmark dataset.
    """

    import csv

    print("Loading benchmark node IDs...")

    node_ids = set()

    with open(
        DATA_FILE,
        "r",
        encoding="utf-8",
        newline=""
    ) as file:

        reader = csv.DictReader(file)

        for row in reader:
            node_ids.add(int(row["source"]))
            node_ids.add(int(row["target"]))

    node_ids = sorted(node_ids)

    print(f"Loaded {len(node_ids):,} node IDs.")

    return node_ids


# ---------------------------------------------------------
# Database operations
# ---------------------------------------------------------

def read_operation(session, node_id):
    """
    Read operation:
    Find a Person node by ID.
    """

    query = """
    MATCH (n:Person {id: $node_id})
    RETURN n.id AS id
    """

    result = session.run(
        query,
        node_id=node_id
    )

    result.consume()


def write_operation(session, source_id, target_id):
    """
    Write operation:
    Create a temporary benchmark relationship.

    The relationship is tagged so it can be removed afterward.
    """

    query = """
    MATCH (source:Person {id: $source_id})
    MATCH (target:Person {id: $target_id})
    CREATE (source)-[:BENCHMARK_WRITE]->(target)
    """

    result = session.run(
        query,
        source_id=source_id,
        target_id=target_id
    )

    result.consume()


# ---------------------------------------------------------
# Single operation
# ---------------------------------------------------------

def execute_operation(
    driver,
    operation_type,
    source_id,
    target_id
):

    start = time.perf_counter()

    with driver.session() as session:

        if operation_type == "read":
            read_operation(
                session,
                source_id
            )

        else:
            write_operation(
                session,
                source_id,
                target_id
            )

    elapsed = time.perf_counter() - start

    return elapsed


# ---------------------------------------------------------
# Warm-up
# ---------------------------------------------------------

def warmup(driver, node_ids):

    print(
        f"Warm-up: {WARMUP_OPERATIONS} operations..."
    )

    random_generator = random.Random(
        RANDOM_SEED
    )

    for _ in range(WARMUP_OPERATIONS):

        source_id = random_generator.choice(
            node_ids
        )

        target_id = random_generator.choice(
            node_ids
        )

        execute_operation(
            driver,
            "read",
            source_id,
            target_id
        )

    print("Warm-up complete.")


# ---------------------------------------------------------
# Mixed workload
# ---------------------------------------------------------

def run_workload(
    driver,
    node_ids,
    concurrency
):

    total_operations = (
        concurrency *
        OPERATIONS_PER_CLIENT
    )

    expected_reads = int(
        total_operations * READ_RATIO
    )

    expected_writes = (
        total_operations -
        expected_reads
    )

    print()
    print("-" * 60)
    print(
        f"Testing concurrency: "
        f"{concurrency} clients"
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

    random_generator = random.Random(
        RANDOM_SEED
    )

    operations = []

    for _ in range(total_operations):

        source_id = random_generator.choice(
            node_ids
        )

        target_id = random_generator.choice(
            node_ids
        )

        if random_generator.random() < READ_RATIO:
            operation_type = "read"
        else:
            operation_type = "write"

        operations.append(
            (
                operation_type,
                source_id,
                target_id
            )
        )

    completed = 0
    failed = 0

    read_count = 0
    write_count = 0

    latencies = []

    start_time = time.perf_counter()

    with ThreadPoolExecutor(
        max_workers=concurrency
    ) as executor:

        futures = [
            executor.submit(
                execute_operation,
                driver,
                operation_type,
                source_id,
                target_id
            )
            for (
                operation_type,
                source_id,
                target_id
            ) in operations
        ]

        for index, future in enumerate(
            as_completed(futures),
            start=1
        ):

            try:

                latency = future.result()

                latencies.append(
                    latency
                )

                operation_type = operations[
                    futures.index(future)
                ][0]

                if operation_type == "read":
                    read_count += 1
                else:
                    write_count += 1

                completed += 1

            except Exception as error:

                failed += 1

                print(
                    f"\nOperation failed: {error}"
                )

            print(
                f"\rCompleted: "
                f"{index}/{total_operations}",
                end="",
                flush=True
            )

    duration = (
        time.perf_counter() -
        start_time
    )

    print()

    successful_ops = completed

    throughput = (
        successful_ops / duration
        if duration > 0
        else 0
    )

    if latencies:

        mean_latency = (
            sum(latencies) /
            len(latencies)
        )

        min_latency = min(latencies)
        max_latency = max(latencies)

    else:

        mean_latency = 0
        min_latency = 0
        max_latency = 0

    print(
        f"Failed: {failed}"
    )

    print(
        f"Actual mix: "
        f"{read_count} reads / "
        f"{write_count} writes"
    )

    print(
        f"Duration: "
        f"{duration:.4f} sec"
    )

    print(
        f"Throughput: "
        f"{throughput:.4f} successful ops/sec"
    )

    print(
        f"Mean latency: "
        f"{mean_latency * 1000:.4f} ms"
    )

    print(
        f"Min latency: "
        f"{min_latency * 1000:.4f} ms"
    )

    print(
        f"Max latency: "
        f"{max_latency * 1000:.4f} ms"
    )

    return {
        "concurrency": concurrency,
        "total_operations": total_operations,
        "completed": completed,
        "failed": failed,
        "reads": read_count,
        "writes": write_count,
        "duration_seconds": round(
            duration,
            4
        ),
        "throughput_ops_per_second": round(
            throughput,
            4
        ),
        "mean_latency_ms": round(
            mean_latency * 1000,
            4
        ),
        "min_latency_ms": round(
            min_latency * 1000,
            4
        ),
        "max_latency_ms": round(
            max_latency * 1000,
            4
        )
    }


# ---------------------------------------------------------
# Cleanup
# ---------------------------------------------------------

def cleanup_writes(driver):

    print()
    print("Cleaning up benchmark writes...")

    with driver.session() as session:

        result = session.run(
            """
            MATCH ()-[r:BENCHMARK_WRITE]->()
            DELETE r
            """
        )

        result.consume()

    print("Benchmark writes cleaned up.")


# ---------------------------------------------------------
# Main
# ---------------------------------------------------------

def main():

    print("=" * 60)
    print("Neo4j Mixed Read/Write Benchmark")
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

    node_ids = load_node_ids()

    driver = GraphDatabase.driver(
        URI,
        auth=(
            USERNAME,
            PASSWORD
        )
    )

    try:

        print()
        print("Checking connectivity...")

        driver.verify_connectivity()

        print(
            "Connected to Neo4j successfully."
        )

        warmup(
            driver,
            node_ids
        )

        results = []

        for concurrency in CONCURRENCY_LEVELS:

            result = run_workload(
                driver,
                node_ids,
                concurrency
            )

            results.append(result)

        cleanup_writes(driver)

        output = {
            "database": "Neo4j",
            "configuration": {
                "random_seed": RANDOM_SEED,
                "concurrency_levels":
                    CONCURRENCY_LEVELS,
                "operations_per_client":
                    OPERATIONS_PER_CLIENT,
                "read_ratio": READ_RATIO,
                "write_ratio": WRITE_RATIO
            },
            "results": results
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
                output,
                file,
                indent=2
            )

        print()
        print("=" * 60)
        print("NEO4J MIXED WORKLOAD RESULTS")
        print("=" * 60)

        for result in results:

            print(
                f"{result['concurrency']} clients: "
                f"{result['throughput_ops_per_second']:.4f} "
                f"successful ops/sec"
            )

        print()
        print(
            f"Results saved to: "
            f"{RESULT_FILE}"
        )

    finally:

        driver.close()


if __name__ == "__main__":
    main()