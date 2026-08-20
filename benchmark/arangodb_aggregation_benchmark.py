import json
import os
import time
from pathlib import Path

from arango import ArangoClient
from dotenv import load_dotenv

# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = PROJECT_ROOT / "results"
RESULT_FILE = RESULTS_DIR / "arangodb_aggregation_benchmark.json"

WARMUP_ITERATIONS = 20
MEASURED_ITERATIONS = 100

load_dotenv(PROJECT_ROOT / ".env")

ARANGODB_HOST = os.getenv("ARANGODB_HOST", "http://127.0.0.1:8529")
ARANGODB_USERNAME = os.getenv("ARANGODB_USERNAME", "root")
ARANGODB_PASSWORD = os.getenv("ARANGODB_PASSWORD", "BenchmarkArango2026")
ARANGODB_DATABASE = "benchmark"


def get_db():
    client = ArangoClient(hosts=ARANGODB_HOST)
    return client.db(ARANGODB_DATABASE, username=ARANGODB_USERNAME, password=ARANGODB_PASSWORD)


def benchmark_query(db, aql_query):
    print(f"Warm-up: {WARMUP_ITERATIONS} iterations...")
    for _ in range(WARMUP_ITERATIONS):
        cursor = db.aql.execute(aql_query)
        list(cursor)

    print("Warm-up complete.")
    print(f"Measurement: {MEASURED_ITERATIONS} iterations...")

    latencies = []
    for _ in range(MEASURED_ITERATIONS):
        start = time.perf_counter()
        cursor = db.aql.execute(aql_query)
        list(cursor)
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


def main():
    print("=" * 60)
    print("ArangoDB Aggregation Benchmark")
    print("=" * 60)
    print()

    db = get_db()

    print()
    print("-" * 60)
    print("Benchmarking node count aggregation")
    print("-" * 60)

    node_count_query = "FOR n IN Person COLLECT WITH COUNT INTO count RETURN count"
    node_count_result = benchmark_query(db, node_count_query)

    print()
    print("-" * 60)
    print("Benchmarking relationship-type aggregation")
    print("-" * 60)

    relationship_query = "FOR r IN knows COLLECT type = 'KNOWS' WITH COUNT INTO count RETURN {relationship_type: type, count: count}"
    rel_count_result = benchmark_query(db, relationship_query)

    results = {
        "database": "ArangoDB",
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
    print("ARANGODB AGGREGATION BENCHMARK RESULTS")
    print("=" * 60)
    print(f"node_count:                 p50={node_count_result['p50_ms']:.4f} ms, p95={node_count_result['p95_ms']:.4f} ms")
    print(f"relationship_type_group_by: p50={rel_count_result['p50_ms']:.4f} ms, p95={rel_count_result['p95_ms']:.4f} ms")


if __name__ == "__main__":
    main()
