import csv
import json
import os
import random
import time
from pathlib import Path

from arango import ArangoClient
from dotenv import load_dotenv

# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = PROJECT_ROOT / "data" / "edges.csv"

load_dotenv(PROJECT_ROOT / ".env")

RESULTS_DIR = PROJECT_ROOT / "results"
RESULT_FILE = RESULTS_DIR / "arangodb_read_benchmark.json"

ARANGODB_HOST = os.getenv("ARANGODB_HOST", "http://127.0.0.1:8529")
ARANGODB_USERNAME = os.getenv("ARANGODB_USERNAME", "root")
ARANGODB_PASSWORD = os.getenv("ARANGODB_PASSWORD", "BenchmarkArango2026")
ARANGODB_DATABASE = "benchmark"

RANDOM_SEED = 42
START_NODE_COUNT = 100

WARMUP_ITERATIONS = 20
MEASURED_ITERATIONS = 100


def get_db():
    client = ArangoClient(hosts=ARANGODB_HOST)
    return client.db(ARANGODB_DATABASE, username=ARANGODB_USERNAME, password=ARANGODB_PASSWORD)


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


def run_benchmark(db, name, aql_query, start_nodes):
    print("-" * 60)
    print(f"Benchmarking {name}")
    print("-" * 60)

    print(f"Warm-up: {WARMUP_ITERATIONS} iterations...")
    for i in range(WARMUP_ITERATIONS):
        node_id = start_nodes[i % len(start_nodes)]
        cursor = db.aql.execute(aql_query, bind_vars={"start_vertex": f"Person/{node_id}"})
        list(cursor)

    print("Warm-up complete.")
    print(f"Measurement: {MEASURED_ITERATIONS} iterations...")

    latencies = []
    for i in range(MEASURED_ITERATIONS):
        node_id = start_nodes[i % len(start_nodes)]
        start = time.perf_counter()
        cursor = db.aql.execute(aql_query, bind_vars={"start_vertex": f"Person/{node_id}"})
        list(cursor)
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
    print("ArangoDB Read / Traversal Benchmark")
    print("=" * 60)
    print()

    db = get_db()
    start_nodes = get_start_nodes()

    one_hop_query = """
    FOR v, e IN 1..1 OUTBOUND @start_vertex knows
    COLLECT WITH COUNT INTO count
    RETURN count
    """

    two_hop_query = """
    FOR v, e IN 2..2 OUTBOUND @start_vertex knows
    COLLECT WITH COUNT INTO count
    RETURN count
    """

    three_hop_query = """
    FOR v, e IN 3..3 OUTBOUND @start_vertex knows
    COLLECT WITH COUNT INTO count
    RETURN count
    """

    print()
    one_hop = run_benchmark(db, "1-hop", one_hop_query, start_nodes)

    print()
    two_hop = run_benchmark(db, "2-hop", two_hop_query, start_nodes)

    print()
    three_hop = run_benchmark(db, "3-hop", three_hop_query, start_nodes)

    results = {
        "database": "ArangoDB",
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
    print("ARANGODB READ BENCHMARK RESULTS")
    print("=" * 60)
    print(f"1-hop: p50={one_hop['p50_ms']:.4f} ms, p95={one_hop['p95_ms']:.4f} ms")
    print(f"2-hop: p50={two_hop['p50_ms']:.4f} ms, p95={two_hop['p95_ms']:.4f} ms")
    print(f"3-hop: p50={three_hop['p50_ms']:.4f} ms, p95={three_hop['p95_ms']:.4f} ms")


if __name__ == "__main__":
    main()
