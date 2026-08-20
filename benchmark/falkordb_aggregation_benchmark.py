import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from falkordb import FalkorDB

# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = PROJECT_ROOT / "results"
RESULT_FILE = RESULTS_DIR / "falkordb_aggregation_benchmark.json"

WARMUP_ITERATIONS = 20
MEASURED_ITERATIONS = 100

load_dotenv(PROJECT_ROOT / ".env")

FALKORDB_HOST = os.getenv("FALKORDB_HOST", "127.0.0.1")
FALKORDB_PORT = int(os.getenv("FALKORDB_PORT", "6379"))
FALKORDB_PASSWORD = os.getenv("FALKORDB_PASSWORD", None)
FALKORDB_USERNAME = os.getenv("FALKORDB_USERNAME", None)
FALKORDB_SSL = os.getenv("FALKORDB_SSL", "false").lower() in ["true", "1", "yes"]

GRAPH_NAME = "benchmark"


def get_client():
    kwargs = {
        "host": FALKORDB_HOST,
        "port": FALKORDB_PORT,
        "ssl": FALKORDB_SSL,
        "socket_timeout": 30
    }
    if FALKORDB_PASSWORD:
        kwargs["password"] = FALKORDB_PASSWORD
    if FALKORDB_USERNAME:
        kwargs["username"] = FALKORDB_USERNAME
    if FALKORDB_SSL:
        kwargs["ssl_cert_reqs"] = None
    return FalkorDB(**kwargs)


def benchmark_query(graph, query):
    print(f"Warm-up: {WARMUP_ITERATIONS} iterations...")
    for _ in range(WARMUP_ITERATIONS):
        graph.query(query)

    print("Warm-up complete.")
    print(f"Measurement: {MEASURED_ITERATIONS} iterations...")

    latencies = []
    for _ in range(MEASURED_ITERATIONS):
        start = time.perf_counter()
        graph.query(query)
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
    print("FalkorDB Aggregation Benchmark")
    print("=" * 60)
    print()

    client = get_client()
    graph = client.select_graph(GRAPH_NAME)

    print()
    print("-" * 60)
    print("Benchmarking node count aggregation")
    print("-" * 60)

    node_count_query = "MATCH (n:Person) RETURN count(n) AS count"
    node_count_result = benchmark_query(graph, node_count_query)

    print()
    print("-" * 60)
    print("Benchmarking relationship-type aggregation")
    print("-" * 60)

    relationship_query = "MATCH ()-[r]->() RETURN type(r) AS relationship_type, count(r) AS count"
    rel_count_result = benchmark_query(graph, relationship_query)

    results = {
        "database": "FalkorDB",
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
    print("FALKORDB AGGREGATION BENCHMARK RESULTS")
    print("=" * 60)
    print(f"node_count:                 p50={node_count_result['p50_ms']:.4f} ms, p95={node_count_result['p95_ms']:.4f} ms")
    print(f"relationship_type_group_by: p50={rel_count_result['p50_ms']:.4f} ms, p95={rel_count_result['p95_ms']:.4f} ms")


if __name__ == "__main__":
    main()
