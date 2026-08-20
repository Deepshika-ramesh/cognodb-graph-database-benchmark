import json
import time
from pathlib import Path

import kuzu

# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
KUZU_DB_PATH = PROJECT_ROOT / "data" / "kuzu_benchmark_db"

RESULTS_DIR = PROJECT_ROOT / "results"
RESULT_FILE = RESULTS_DIR / "kuzu_aggregation_benchmark.json"

WARMUP_ITERATIONS = 20
MEASURED_ITERATIONS = 100


def benchmark_query(conn, query):
    print(f"Warm-up: {WARMUP_ITERATIONS} iterations...")
    for _ in range(WARMUP_ITERATIONS):
        res = conn.execute(query)
        while res.has_next():
            res.get_next()

    print("Warm-up complete.")
    print(f"Measurement: {MEASURED_ITERATIONS} iterations...")

    latencies = []
    for _ in range(MEASURED_ITERATIONS):
        start = time.perf_counter()
        res = conn.execute(query)
        while res.has_next():
            res.get_next()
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
    print("Kùzu Aggregation Benchmark")
    print("=" * 60)
    print()
    print("Configuration:")
    print(f"  Warm-up iterations:  {WARMUP_ITERATIONS}")
    print(f"  Measured iterations: {MEASURED_ITERATIONS}")

    db = kuzu.Database(str(KUZU_DB_PATH))
    conn = kuzu.Connection(db)

    print()
    print("-" * 60)
    print("Benchmarking node count aggregation")
    print("-" * 60)

    node_count_query = "MATCH (n:Person) RETURN count(n) AS count;"
    node_count_result = benchmark_query(conn, node_count_query)

    print()
    print("-" * 60)
    print("Benchmarking relationship-type aggregation")
    print("-" * 60)

    # In Kùzu, label(r) or count of KNOWS table
    relationship_query = "MATCH ()-[r:KNOWS]->() RETURN 'KNOWS' AS relationship_type, count(r) AS count;"
    rel_count_result = benchmark_query(conn, relationship_query)

    results = {
        "database": "Kùzu",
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
    print("KÙZU AGGREGATION BENCHMARK RESULTS")
    print("=" * 60)
    print(f"node_count:                 p50={node_count_result['p50_ms']:.4f} ms, p95={node_count_result['p95_ms']:.4f} ms")
    print(f"relationship_type_group_by: p50={rel_count_result['p50_ms']:.4f} ms, p95={rel_count_result['p95_ms']:.4f} ms")


if __name__ == "__main__":
    main()
