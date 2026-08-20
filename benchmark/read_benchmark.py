import json
import os
import random
import statistics
import time
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase


# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent

RESULTS_DIR = PROJECT_ROOT / "results"
RESULT_FILE = RESULTS_DIR / "cognodb_read_benchmark.json"

load_dotenv(PROJECT_ROOT / ".env")

URI = os.getenv("COGNODB_URI")
USERNAME = os.getenv("COGNODB_USERNAME")
PASSWORD = os.getenv("COGNODB_PASSWORD")


# Number of warm-up executions before measurements.
WARMUP_ITERATIONS = 20

# Number of measured executions per workload.
MEASURED_ITERATIONS = 100

# Fixed seed makes the benchmark reproducible.
RANDOM_SEED = 42

# Number of traversal start nodes used by the benchmark.
START_NODE_COUNT = 100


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
# Query definitions
# ---------------------------------------------------------

QUERIES = {
    "1-hop": """
        MATCH (start:Person {id: $start_id})
              -[:KNOWS]->
              (neighbor)
        RETURN count(neighbor) AS result
    """,

    "2-hop": """
        MATCH (start:Person {id: $start_id})
              -[:KNOWS*2]->
              (neighbor)
        RETURN count(neighbor) AS result
    """,

    "3-hop": """
        MATCH (start:Person {id: $start_id})
              -[:KNOWS*3]->
              (neighbor)
        RETURN count(neighbor) AS result
    """
}


# ---------------------------------------------------------
# Start-node selection
# ---------------------------------------------------------

def get_start_nodes(driver):
    """
    Select deterministic benchmark start nodes.

    Only nodes with at least one outgoing KNOWS relationship
    are eligible. This prevents isolated nodes from
    dominating traversal measurements.
    """

    query = """
        MATCH (p:Person)-[:KNOWS]->()
        RETURN DISTINCT p.id AS id
    """

    with driver.session() as session:

        result = session.run(query)

        eligible_nodes = [
            int(record["id"])
            for record in result
        ]

    if len(eligible_nodes) < START_NODE_COUNT:
        raise RuntimeError(
            f"Only {len(eligible_nodes)} eligible start nodes "
            f"were found; {START_NODE_COUNT} are required."
        )

    rng = random.Random(RANDOM_SEED)

    start_nodes = rng.sample(
        eligible_nodes,
        START_NODE_COUNT
    )

    return start_nodes


# ---------------------------------------------------------
# Query execution
# ---------------------------------------------------------

def execute_query(session, query, start_id):
    """
    Execute one traversal query and consume the result.

    The returned value is intentionally small because the
    benchmark measures database/query latency rather than
    network transfer of potentially large result sets.
    """

    result = session.run(
        query,
        start_id=start_id
    )

    record = result.single()

    if record is None:
        raise RuntimeError(
            f"Query returned no result for start node {start_id}"
        )

    return record["result"]


# ---------------------------------------------------------
# Percentile calculation
# ---------------------------------------------------------

def percentile(values, percentile):
    """
    Calculate a percentile using linear interpolation.
    """

    if not values:
        return 0.0

    sorted_values = sorted(values)

    if len(sorted_values) == 1:
        return float(sorted_values[0])

    position = (
        (len(sorted_values) - 1)
        * percentile
        / 100
    )

    lower = int(position)
    upper = lower + 1

    if upper >= len(sorted_values):
        return float(sorted_values[lower])

    fraction = position - lower

    return (
        sorted_values[lower]
        + (
            sorted_values[upper]
            - sorted_values[lower]
        )
        * fraction
    )


# ---------------------------------------------------------
# Benchmark one workload
# ---------------------------------------------------------

def benchmark_workload(
    session,
    workload_name,
    query,
    start_nodes
):
    """
    Run warm-up iterations followed by measured iterations.

    Start nodes are cycled through deterministically.
    """

    print()
    print("-" * 60)
    print(f"Benchmarking {workload_name}")
    print("-" * 60)

    # -----------------------------------------------------
    # Warm-up
    # -----------------------------------------------------

    print(
        f"Warm-up: {WARMUP_ITERATIONS} iterations..."
    )

    for i in range(WARMUP_ITERATIONS):

        start_id = start_nodes[
            i % len(start_nodes)
        ]

        execute_query(
            session,
            query,
            start_id
        )

    print("Warm-up complete.")

    # -----------------------------------------------------
    # Measurements
    # -----------------------------------------------------

    latencies_ms = []
    result_counts = []

    print(
        f"Measurement: "
        f"{MEASURED_ITERATIONS} iterations..."
    )

    for i in range(MEASURED_ITERATIONS):

        start_id = start_nodes[
            i % len(start_nodes)
        ]

        start = time.perf_counter()

        result_count = execute_query(
            session,
            query,
            start_id
        )

        elapsed = (
            time.perf_counter()
            - start
        )

        latency_ms = elapsed * 1000

        latencies_ms.append(
            latency_ms
        )

        result_counts.append(
            int(result_count)
        )

    # -----------------------------------------------------
    # Statistics
    # -----------------------------------------------------

    result = {
        "workload": workload_name,

        "warmup_iterations": WARMUP_ITERATIONS,

        "measured_iterations": MEASURED_ITERATIONS,

        "start_node_count": len(start_nodes),

        "latency_ms": {
            "p50": round(
                percentile(
                    latencies_ms,
                    50
                ),
                4
            ),

            "p95": round(
                percentile(
                    latencies_ms,
                    95
                ),
                4
            ),

            "mean": round(
                statistics.mean(latencies_ms),
                4
            ),

            "min": round(
                min(latencies_ms),
                4
            ),

            "max": round(
                max(latencies_ms),
                4
            )
        },

        "result_count": {
            "min": min(result_counts),
            "max": max(result_counts),
            "mean": round(
                statistics.mean(result_counts),
                2
            )
        }
    }

    print(
        f"p50:  {result['latency_ms']['p50']:.4f} ms"
    )

    print(
        f"p95:  {result['latency_ms']['p95']:.4f} ms"
    )

    print(
        f"mean: {result['latency_ms']['mean']:.4f} ms"
    )

    print(
        f"min:  {result['latency_ms']['min']:.4f} ms"
    )

    print(
        f"max:  {result['latency_ms']['max']:.4f} ms"
    )

    return result


# ---------------------------------------------------------
# Main benchmark
# ---------------------------------------------------------

def main():

    print("=" * 60)
    print("CognoDB Read / Traversal Benchmark")
    print("=" * 60)

    print()
    print("Configuration:")
    print(
        f"  Random seed:       {RANDOM_SEED}"
    )
    print(
        f"  Start nodes:       {START_NODE_COUNT}"
    )
    print(
        f"  Warm-up iterations:{WARMUP_ITERATIONS}"
    )
    print(
        f"  Measured iterations:{MEASURED_ITERATIONS}"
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
        # Select start nodes
        # -------------------------------------------------

        print()
        print("Selecting benchmark start nodes...")

        start_nodes = get_start_nodes(
            driver
        )

        print(
            f"Selected {len(start_nodes)} "
            f"start nodes."
        )

        print(
            f"Random seed: {RANDOM_SEED}"
        )

        # -------------------------------------------------
        # Run workloads
        # -------------------------------------------------

        benchmark_results = []

        with driver.session() as session:

            for workload_name, query in QUERIES.items():

                result = benchmark_workload(
                    session,
                    workload_name,
                    query,
                    start_nodes
                )

                benchmark_results.append(
                    result
                )

        # -------------------------------------------------
        # Build output
        # -------------------------------------------------

        results = {

            "database": "CognoDB",

            "benchmark": "read_traversal",

            "configuration": {
                "random_seed": RANDOM_SEED,
                "start_node_count": len(start_nodes),
                "warmup_iterations": WARMUP_ITERATIONS,
                "measured_iterations": MEASURED_ITERATIONS
            },

            "methodology": {
                "start_nodes": (
                    "Nodes with at least one outgoing "
                    "KNOWS relationship"
                ),
                "latency_unit": "milliseconds",
                "measurement": (
                    "Client-observed wall-clock latency "
                    "using time.perf_counter()"
                ),
                "result_transfer": (
                    "Only an aggregate count is returned "
                    "to avoid measuring large result transfer"
                )
            },

            "start_nodes": start_nodes,

            "workloads": benchmark_results
        }

        # -------------------------------------------------
        # Save results
        # -------------------------------------------------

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
        # Final summary
        # -------------------------------------------------

        print()
        print("=" * 60)
        print("READ BENCHMARK RESULTS")
        print("=" * 60)

        for result in benchmark_results:

            latency = result["latency_ms"]

            print(
                f"{result['workload']:>5}: "
                f"p50={latency['p50']:.4f} ms, "
                f"p95={latency['p95']:.4f} ms"
            )

        print()
        print(
            f"Results saved to: {RESULT_FILE}"
        )

    finally:

        driver.close()


# ---------------------------------------------------------
# Entry point
# ---------------------------------------------------------

if __name__ == "__main__":
    main()