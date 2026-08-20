import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase


# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = PROJECT_ROOT / "results"
RESULT_FILE = RESULTS_DIR / "neo4j_aggregation_benchmark.json"

WARMUP_ITERATIONS = 20
MEASURED_ITERATIONS = 100

load_dotenv(PROJECT_ROOT / ".env")

# Use local Neo4j, not CognoDB
URI = "bolt://127.0.0.1:7687"
USERNAME = "neo4j"
PASSWORD = "BenchmarkNeo4j2026"


# ---------------------------------------------------------
# Benchmark helper
# ---------------------------------------------------------

def benchmark_query(driver, query):
    """
    Execute warm-up iterations followed by measured iterations.
    Returns latency statistics in milliseconds.
    """

    print(f"Warm-up: {WARMUP_ITERATIONS} iterations...")

    with driver.session() as session:
        for _ in range(WARMUP_ITERATIONS):
            result = session.run(query)
            result.consume()

    print("Warm-up complete.")
    print(f"Measurement: {MEASURED_ITERATIONS} iterations...")

    latencies = []

    with driver.session() as session:
        for _ in range(MEASURED_ITERATIONS):

            start = time.perf_counter()

            result = session.run(query)
            result.consume()

            elapsed = time.perf_counter() - start

            latencies.append(elapsed * 1000)

    latencies.sort()

    p50 = latencies[len(latencies) // 2]

    p95_index = int(len(latencies) * 0.95) - 1
    p95 = latencies[max(0, p95_index)]

    mean = sum(latencies) / len(latencies)
    minimum = min(latencies)
    maximum = max(latencies)

    print(f"p50:  {p50:.4f} ms")
    print(f"p95:  {p95:.4f} ms")
    print(f"mean: {mean:.4f} ms")
    print(f"min:  {minimum:.4f} ms")
    print(f"max:  {maximum:.4f} ms")

    return {
        "p50_ms": round(p50, 4),
        "p95_ms": round(p95, 4),
        "mean_ms": round(mean, 4),
        "min_ms": round(minimum, 4),
        "max_ms": round(maximum, 4)
    }


# ---------------------------------------------------------
# Main benchmark
# ---------------------------------------------------------

def main():

    print("=" * 60)
    print("Neo4j Aggregation Benchmark")
    print("=" * 60)

    print()
    print("Configuration:")
    print(f"  Warm-up iterations: {WARMUP_ITERATIONS}")
    print(f"  Measured iterations: {MEASURED_ITERATIONS}")

    driver = GraphDatabase.driver(
        URI,
        auth=(USERNAME, PASSWORD)
    )

    try:

        print()
        print("Checking connectivity...")

        driver.verify_connectivity()

        print("Connected to Neo4j successfully.")

        # -------------------------------------------------
        # Node count
        # -------------------------------------------------

        print()
        print("-" * 60)
        print("Benchmarking node count aggregation")
        print("-" * 60)

        node_count_query = """
        MATCH (n:Person)
        RETURN count(n) AS count
        """

        node_count_result = benchmark_query(
            driver,
            node_count_query
        )

        # -------------------------------------------------
        # Relationship type aggregation
        # -------------------------------------------------

        print()
        print("-" * 60)
        print("Benchmarking relationship-type aggregation")
        print("-" * 60)

        relationship_query = """
        MATCH ()-[r]->()
        RETURN type(r) AS relationship_type, count(r) AS count
        ORDER BY relationship_type
        """

        relationship_result = benchmark_query(
            driver,
            relationship_query
        )

        # -------------------------------------------------
        # Save results
        # -------------------------------------------------

        results = {
            "database": "Neo4j",
            "configuration": {
                "warmup_iterations": WARMUP_ITERATIONS,
                "measured_iterations": MEASURED_ITERATIONS
            },
            "benchmarks": {
                "node_count": node_count_result,
                "relationship_type_group_by": relationship_result
            }
        }

        RESULTS_DIR.mkdir(exist_ok=True)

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
        # Print results
        # -------------------------------------------------

        print()
        print("=" * 60)
        print("NEO4J AGGREGATION BENCHMARK RESULTS")
        print("=" * 60)

        print(
            f"node_count: "
            f"p50={node_count_result['p50_ms']:.4f} ms, "
            f"p95={node_count_result['p95_ms']:.4f} ms"
        )

        print(
            f"relationship_type_group_by: "
            f"p50={relationship_result['p50_ms']:.4f} ms, "
            f"p95={relationship_result['p95_ms']:.4f} ms"
        )

        print()
        print(f"Results saved to: {RESULT_FILE}")

    finally:
        driver.close()


if __name__ == "__main__":
    main()