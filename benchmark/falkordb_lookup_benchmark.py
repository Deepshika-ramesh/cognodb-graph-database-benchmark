import csv
import json
import os
import random
import time
from pathlib import Path

from dotenv import load_dotenv
from falkordb import FalkorDB

# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = PROJECT_ROOT / "data" / "edges.csv"

load_dotenv(PROJECT_ROOT / ".env")

RESULTS_DIR = PROJECT_ROOT / "results"
RESULT_FILE = RESULTS_DIR / "falkordb_lookup_benchmark.json"

FALKORDB_HOST = os.getenv("FALKORDB_HOST", "127.0.0.1")
FALKORDB_PORT = int(os.getenv("FALKORDB_PORT", "6379"))
FALKORDB_PASSWORD = os.getenv("FALKORDB_PASSWORD", None)
FALKORDB_USERNAME = os.getenv("FALKORDB_USERNAME", None)
FALKORDB_SSL = os.getenv("FALKORDB_SSL", "false").lower() in ["true", "1", "yes"]

GRAPH_NAME = "benchmark"

RANDOM_SEED = 42
LOOKUP_COUNT = 100

WARMUP_ITERATIONS = 20
MEASURED_ITERATIONS = 100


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


def get_lookup_nodes():
    print(f"Reading lookup IDs from: {DATA_FILE}")

    nodes = set()
    with open(DATA_FILE, "r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        for row in reader:
            nodes.add(int(row["source"]))
            nodes.add(int(row["target"]))

    nodes = sorted(nodes)
    random.seed(RANDOM_SEED)
    lookup_ids = random.sample(nodes, LOOKUP_COUNT)

    print(f"Selected {len(lookup_ids)} lookup IDs.")
    print(f"Random seed: {RANDOM_SEED}")
    return lookup_ids


def run_benchmark(graph, name, query, parameters_func):
    print("-" * 60)
    print(f"Benchmarking {name}")
    print("-" * 60)

    print(f"Warm-up: {WARMUP_ITERATIONS} iterations...")
    for i in range(WARMUP_ITERATIONS):
        params = parameters_func(i)
        graph.query(query, params)

    print("Warm-up complete.")
    print(f"Measurement: {MEASURED_ITERATIONS} iterations...")

    latencies = []
    for i in range(MEASURED_ITERATIONS):
        params = parameters_func(i)
        start = time.perf_counter()
        graph.query(query, params)
        elapsed = (time.perf_counter() - start) * 1000
        latencies.append(elapsed)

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
    print("FalkorDB Lookup Benchmark")
    print("=" * 60)
    print()

    client = get_client()
    graph = client.select_graph(GRAPH_NAME)

    lookup_ids = get_lookup_nodes()

    indexed_query = "MATCH (n:Person {id: $node_id}) RETURN n.id AS id"
    non_indexed_query = "MATCH (n:Person) WHERE n.id = $node_id RETURN n.id AS id"
    label_range_query = "MATCH (n:Person) WHERE n.id >= $lower AND n.id < $upper RETURN count(n) AS count"

    def indexed_params(i):
        return {"node_id": lookup_ids[i % len(lookup_ids)]}

    def non_indexed_params(i):
        return {"node_id": lookup_ids[i % len(lookup_ids)]}

    def range_params(i):
        node_id = lookup_ids[i % len(lookup_ids)]
        return {"lower": node_id, "upper": node_id + 100}

    print()
    indexed_result = run_benchmark(graph, "indexed point lookup", indexed_query, indexed_params)

    print()
    non_indexed_result = run_benchmark(graph, "non-indexed filtered lookup", non_indexed_query, non_indexed_params)

    print()
    range_result = run_benchmark(graph, "label/range filtered lookup", label_range_query, range_params)

    results = {
        "database": "FalkorDB",
        "configuration": {
            "random_seed": RANDOM_SEED,
            "lookup_nodes": LOOKUP_COUNT,
            "warmup_iterations": WARMUP_ITERATIONS,
            "measured_iterations": MEASURED_ITERATIONS
        },
        "benchmarks": {
            "indexed_point_lookup": indexed_result,
            "non_indexed_filtered_lookup": non_indexed_result,
            "label_range_filtered_lookup": range_result
        }
    }

    RESULTS_DIR.mkdir(exist_ok=True)
    with open(RESULT_FILE, "w", encoding="utf-8") as file:
        json.dump(results, file, indent=2)

    print()
    print("=" * 60)
    print("FALKORDB LOOKUP BENCHMARK RESULTS")
    print("=" * 60)
    print(f"indexed_point_lookup: p50={indexed_result['p50_ms']:.4f} ms, p95={indexed_result['p95_ms']:.4f} ms")
    print(f"non_indexed_filtered_lookup: p50={non_indexed_result['p50_ms']:.4f} ms, p95={non_indexed_result['p95_ms']:.4f} ms")
    print(f"label_range_filtered_lookup: p50={range_result['p50_ms']:.4f} ms, p95={range_result['p95_ms']:.4f} ms")


if __name__ == "__main__":
    main()
