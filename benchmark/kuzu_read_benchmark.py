import csv
import json
import random
import time
from pathlib import Path

import kuzu

# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = PROJECT_ROOT / "data" / "edges.csv"
KUZU_DB_PATH = PROJECT_ROOT / "data" / "kuzu_benchmark_db"

RESULTS_DIR = PROJECT_ROOT / "results"
RESULT_FILE = RESULTS_DIR / "kuzu_read_benchmark.json"

RANDOM_SEED = 42
START_NODE_COUNT = 100

WARMUP_ITERATIONS = 20
MEASURED_ITERATIONS = 100


def get_start_nodes():
    print(f"Reading benchmark nodes from: {DATA_FILE}")

    outgoing_nodes = set()
    with open(DATA_FILE, "r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        for row in reader:
            outgoing_nodes.add(int(row["source"]))

    outgoing_nodes = sorted(outgoing_nodes)
    print(f"Eligible start nodes: {len(outgoing_nodes):,}")

    random.seed(RANDOM_SEED)
    sample = random.sample(outgoing_nodes, START_NODE_COUNT)

    print(f"Selected {len(sample)} start nodes.")
    print(f"Random seed: {RANDOM_SEED}")
    return sample


def run_benchmark(conn, name, query_template, start_nodes):
    print("-" * 60)
    print(f"Benchmarking {name}")
    print("-" * 60)

    print(f"Warm-up: {WARMUP_ITERATIONS} iterations...")
    for i in range(WARMUP_ITERATIONS):
        node_id = start_nodes[i % len(start_nodes)]
        query = query_template.format(node_id=node_id)
        res = conn.execute(query)
        while res.has_next():
            res.get_next()

    print("Warm-up complete.")
    print(f"Measurement: {MEASURED_ITERATIONS} iterations...")

    latencies = []
    for i in range(MEASURED_ITERATIONS):
        node_id = start_nodes[i % len(start_nodes)]
        query = query_template.format(node_id=node_id)

        start = time.perf_counter()
        res = conn.execute(query)
        while res.has_next():
            res.get_next()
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
    print("Kùzu Read / Traversal Benchmark")
    print("=" * 60)
    print()
    print("Configuration:")
    print(f"  Random seed:         {RANDOM_SEED}")
    print(f"  Start nodes:         {START_NODE_COUNT}")
    print(f"  Warm-up iterations:  {WARMUP_ITERATIONS}")
    print(f"  Measured iterations: {MEASURED_ITERATIONS}")

    db = kuzu.Database(str(KUZU_DB_PATH))
    conn = kuzu.Connection(db)

    print("\nSelecting benchmark start nodes...")
    start_nodes = get_start_nodes()

    one_hop_query = "MATCH (start:Person {{id: {node_id}}})-[:KNOWS]->(neighbor) RETURN count(neighbor) AS count;"
    two_hop_query = "MATCH (start:Person {{id: {node_id}}})-[:KNOWS]->(n1)-[:KNOWS]->(n2) RETURN count(n2) AS count;"
    three_hop_query = "MATCH (start:Person {{id: {node_id}}})-[:KNOWS]->(n1)-[:KNOWS]->(n2)-[:KNOWS]->(n3) RETURN count(n3) AS count;"

    print()
    one_hop = run_benchmark(conn, "1-hop", one_hop_query, start_nodes)

    print()
    two_hop = run_benchmark(conn, "2-hop", two_hop_query, start_nodes)

    print()
    three_hop = run_benchmark(conn, "3-hop", three_hop_query, start_nodes)

    results = {
        "database": "Kùzu",
        "configuration": {
            "random_seed": RANDOM_SEED,
            "start_nodes": START_NODE_COUNT,
            "warmup_iterations": WARMUP_ITERATIONS,
            "measured_iterations": MEASURED_ITERATIONS
        },
        "benchmarks": {
            "1-hop": one_hop,
            "2-hop": two_hop,
            "3-hop": three_hop
        }
    }

    RESULTS_DIR.mkdir(exist_ok=True)
    with open(RESULT_FILE, "w", encoding="utf-8") as file:
        json.dump(results, file, indent=2)

    print()
    print("=" * 60)
    print("KÙZU READ BENCHMARK RESULTS")
    print("=" * 60)
    print(f"1-hop: p50={one_hop['p50_ms']:.4f} ms, p95={one_hop['p95_ms']:.4f} ms")
    print(f"2-hop: p50={two_hop['p50_ms']:.4f} ms, p95={two_hop['p95_ms']:.4f} ms")
    print(f"3-hop: p50={three_hop['p50_ms']:.4f} ms, p95={three_hop['p95_ms']:.4f} ms")


if __name__ == "__main__":
    main()
