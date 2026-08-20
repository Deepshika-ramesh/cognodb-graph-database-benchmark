import json
import os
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
RESULT_FILE = (
    RESULTS_DIR / "cognodb_aggregation_benchmark.json"
)

load_dotenv(PROJECT_ROOT / ".env")

URI = os.getenv("COGNODB_URI")
USERNAME = os.getenv("COGNODB_USERNAME")
PASSWORD = os.getenv("COGNODB_PASSWORD")

WARMUP_ITERATIONS = 20
MEASURED_ITERATIONS = 100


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

NODE_COUNT_QUERY = """
    MATCH (p:Person)
    RETURN count(p) AS result
"""


RELATIONSHIP_GROUP_QUERY = """
    MATCH ()-[r:KNOWS]->()
    RETURN type(r) AS relationship_type,
           count(r) AS result
"""


# ---------------------------------------------------------
# Percentile
# ---------------------------------------------------------

def percentile(values, percentile_value):

    if not values:
        return 0.0

    sorted_values = sorted(values)

    if len(sorted_values) == 1:
        return float(sorted_values[0])

    position = (
        (len(sorted_values) - 1)
        * percentile_value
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
# Execute node count
# ---------------------------------------------------------

def execute_node_count(session):

    result = session.run(
        NODE_COUNT_QUERY
    )

    record = result.single()

    if record is None:
        raise RuntimeError(
            "Node count query returned no result."
        )

    return int(record["result"])


# ---------------------------------------------------------
# Execute relationship grouping
# ---------------------------------------------------------

def execute_relationship_group(session):

    result = session.run(
        RELATIONSHIP_GROUP_QUERY
    )

    records = list(result)

    if not records:
        raise RuntimeError(
            "Relationship aggregation returned no results."
        )

    return {
        record["relationship_type"]:
        int(record["result"])
        for record in records
    }


# ---------------------------------------------------------
# Build latency statistics
# ---------------------------------------------------------

def build_result(
    workload,
    latencies,
    validation_value
):

    result = {
        "workload": workload,

        "warmup_iterations": (
            WARMUP_ITERATIONS
        ),

        "measured_iterations": (
            MEASURED_ITERATIONS
        ),

        "latency_ms": {

            "p50": round(
                percentile(
                    latencies,
                    50
                ),
                4
            ),

            "p95": round(
                percentile(
                    latencies,
                    95
                ),
                4
            ),

            "mean": round(
                statistics.mean(latencies),
                4
            ),

            "min": round(
                min(latencies),
                4
            ),

            "max": round(
                max(latencies),
                4
            )
        },

        "validation": validation_value
    }

    latency = result["latency_ms"]

    print(
        f"p50:  {latency['p50']:.4f} ms"
    )

    print(
        f"p95:  {latency['p95']:.4f} ms"
    )

    print(
        f"mean: {latency['mean']:.4f} ms"
    )

    print(
        f"min:  {latency['min']:.4f} ms"
    )

    print(
        f"max:  {latency['max']:.4f} ms"
    )

    return result


# ---------------------------------------------------------
# Benchmark node count
# ---------------------------------------------------------

def benchmark_node_count(session):

    print()
    print("-" * 60)
    print("Benchmarking node count aggregation")
    print("-" * 60)

    print(
        f"Warm-up: {WARMUP_ITERATIONS} iterations..."
    )

    for _ in range(WARMUP_ITERATIONS):

        execute_node_count(
            session
        )

    print("Warm-up complete.")

    latencies = []

    print(
        f"Measurement: "
        f"{MEASURED_ITERATIONS} iterations..."
    )

    validation_value = None

    for _ in range(MEASURED_ITERATIONS):

        start = time.perf_counter()

        result = execute_node_count(
            session
        )

        elapsed = (
            time.perf_counter()
            - start
        )

        latencies.append(
            elapsed * 1000
        )

        validation_value = result

    return build_result(
        "node_count",
        latencies,
        {
            "node_count": validation_value
        }
    )


# ---------------------------------------------------------
# Benchmark relationship grouping
# ---------------------------------------------------------

def benchmark_relationship_group(
    session
):

    print()
    print("-" * 60)
    print(
        "Benchmarking relationship-type aggregation"
    )
    print("-" * 60)

    print(
        f"Warm-up: {WARMUP_ITERATIONS} iterations..."
    )

    for _ in range(WARMUP_ITERATIONS):

        execute_relationship_group(
            session
        )

    print("Warm-up complete.")

    latencies = []

    print(
        f"Measurement: "
        f"{MEASURED_ITERATIONS} iterations..."
    )

    validation_value = None

    for _ in range(MEASURED_ITERATIONS):

        start = time.perf_counter()

        result = execute_relationship_group(
            session
        )

        elapsed = (
            time.perf_counter()
            - start
        )

        latencies.append(
            elapsed * 1000
        )

        validation_value = result

    return build_result(
        "relationship_type_group_by",
        latencies,
        {
            "relationship_counts":
                validation_value
        }
    )


# ---------------------------------------------------------
# Main
# ---------------------------------------------------------

def main():

    print("=" * 60)
    print("CognoDB Aggregation Benchmark")
    print("=" * 60)

    print()
    print("Configuration:")
    print(
        f"  Warm-up iterations: "
        f"{WARMUP_ITERATIONS}"
    )

    print(
        f"  Measured iterations: "
        f"{MEASURED_ITERATIONS}"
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
        # Run workloads
        # -------------------------------------------------

        with driver.session() as session:

            node_count_result = (
                benchmark_node_count(
                    session
                )
            )

            relationship_group_result = (
                benchmark_relationship_group(
                    session
                )
            )

        # -------------------------------------------------
        # Build output
        # -------------------------------------------------

        results = {

            "database": "CognoDB",

            "benchmark": "aggregation",

            "configuration": {
                "warmup_iterations":
                    WARMUP_ITERATIONS,

                "measured_iterations":
                    MEASURED_ITERATIONS
            },

            "methodology": {

                "node_count": (
                    "Count all Person nodes"
                ),

                "relationship_type_group_by": (
                    "Group KNOWS relationships "
                    "by relationship type"
                ),

                "latency_unit": (
                    "milliseconds"
                ),

                "measurement": (
                    "Client-observed wall-clock "
                    "latency using "
                    "time.perf_counter()"
                )
            },

            "workloads": [
                node_count_result,
                relationship_group_result
            ]
        }

        # -------------------------------------------------
        # Save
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
        # Summary
        # -------------------------------------------------

        print()
        print("=" * 60)
        print("AGGREGATION BENCHMARK RESULTS")
        print("=" * 60)

        for workload in results["workloads"]:

            latency = workload["latency_ms"]

            print(
                f"{workload['workload']}: "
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