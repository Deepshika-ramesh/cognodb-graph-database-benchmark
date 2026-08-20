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
RESULT_FILE = RESULTS_DIR / "memgraph_aggregation_benchmark.json"

WARMUP_ITERATIONS = 20
MEASURED_ITERATIONS = 100

load_dotenv(PROJECT_ROOT / ".env")

MEMGRAPH_URI = os.getenv("MEMGRAPH_URI", "bolt://127.0.0.1:7687")
if MEMGRAPH_URI.startswith("bolt+s://"):
    MEMGRAPH_URI = MEMGRAPH_URI.replace("bolt+s://", "bolt+ssc://")
elif MEMGRAPH_URI.startswith("neo4j+s://"):
    MEMGRAPH_URI = MEMGRAPH_URI.replace("neo4j+s://", "neo4j+ssc://")

MEMGRAPH_USERNAME = os.getenv("MEMGRAPH_USERNAME", "")
MEMGRAPH_PASSWORD = os.getenv("MEMGRAPH_PASSWORD", "")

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
    count = len(latencies)
    p50 = latencies[int(0.50 * (count - 1))]
    p95 = latencies[int(0.95 * (count - 1))]
    mean = sum(latencies) / count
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
    print("Memgraph Aggregation Benchmark")
    print("=" * 60)
    print()
    print("Configuration:")
    print(f"  Warm-up iterations:  {WARMUP_ITERATIONS}")
    print(f"  Measured iterations: {MEASURED_ITERATIONS}")

    auth = (MEMGRAPH_USERNAME, MEMGRAPH_PASSWORD) if MEMGRAPH_PASSWORD else None
    driver = GraphDatabase.driver(MEMGRAPH_URI, auth=auth)

    try:
        print()
        print("Checking connectivity...")
        driver.verify_connectivity()
        print("Connected to Memgraph successfully.")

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

        node_count_result = benchmark_query(driver, node_count_query)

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

        rel_count_result = benchmark_query(driver, relationship_query)

        results = {
            "database": "Memgraph",
            "configuration": {
                "warmup_iterations": WARMUP_ITERATIONS,
                "measured_iterations": MEASURED_ITERATIONS
            },
            "benchmarks": {
                "node_count": node_count_result,
                "relationship_type_group_by": rel_count_result
            }
        }

        RESULTS_DIR.mkdir(exist_ok=True)
        with open(RESULT_FILE, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2)

        print()
        print("=" * 60)
        print("MEMGRAPH AGGREGATION BENCHMARK RESULTS")
        print("=" * 60)
        print(f"node_count:                 p50={node_count_result['p50_ms']:.4f} ms, p95={node_count_result['p95_ms']:.4f} ms")
        print(f"relationship_type_group_by: p50={rel_count_result['p50_ms']:.4f} ms, p95={rel_count_result['p95_ms']:.4f} ms")

    finally:
        driver.close()


if __name__ == "__main__":
    main()
