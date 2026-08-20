import csv
import json
import os
import random
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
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
RESULT_FILE = RESULTS_DIR / "falkordb_mixed_workload.json"

FALKORDB_HOST = os.getenv("FALKORDB_HOST", "127.0.0.1")
FALKORDB_PORT = int(os.getenv("FALKORDB_PORT", "6379"))
FALKORDB_PASSWORD = os.getenv("FALKORDB_PASSWORD", None)
FALKORDB_USERNAME = os.getenv("FALKORDB_USERNAME", None)
FALKORDB_SSL = os.getenv("FALKORDB_SSL", "false").lower() in ["true", "1", "yes"]

GRAPH_NAME = "benchmark"

RANDOM_SEED = 42

CONCURRENCY_LEVELS = [1, 10, 40]
OPERATIONS_PER_CLIENT = 50

READ_RATIO = 0.80
WRITE_RATIO = 0.20

WARMUP_OPERATIONS = 10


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


def load_node_ids():
    print("Loading benchmark node IDs...")
    node_ids = set()
    with open(DATA_FILE, "r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        for row in reader:
            node_ids.add(int(row["source"]))
            node_ids.add(int(row["target"]))

    node_ids = sorted(node_ids)
    print(f"Loaded {len(node_ids):,} node IDs.")
    return node_ids


def execute_operation(client, operation_type, source_id, target_id):
    graph = client.select_graph(GRAPH_NAME)
    start = time.perf_counter()

    if operation_type == "read":
        query = "MATCH (n:Person {id: $node_id}) RETURN n.id AS id"
        graph.query(query, {"node_id": source_id})
    else:
        query = """
        MATCH (source:Person {id: $source_id})
        MATCH (target:Person {id: $target_id})
        CREATE (source)-[:BENCHMARK_WRITE]->(target)
        """
        graph.query(query, {"source_id": source_id, "target_id": target_id})

    elapsed = time.perf_counter() - start
    return elapsed


def warmup(client, node_ids):
    print(f"Warm-up: {WARMUP_OPERATIONS} operations...")
    random_generator = random.Random(RANDOM_SEED)
    for _ in range(WARMUP_OPERATIONS):
        source_id = random_generator.choice(node_ids)
        target_id = random_generator.choice(node_ids)
        execute_operation(client, "read", source_id, target_id)
    print("Warm-up complete.")


def run_workload(client, node_ids, concurrency):
    total_operations = concurrency * OPERATIONS_PER_CLIENT
    expected_reads = int(total_operations * READ_RATIO)
    expected_writes = total_operations - expected_reads

    print()
    print("-" * 60)
    print(f"Testing concurrency: {concurrency} clients")
    print(f"Total operations:    {total_operations}")
    print(f"Target mix:          {READ_RATIO * 100:.0f}% read / {WRITE_RATIO * 100:.0f}% write")
    print(f"Expected reads:      {expected_reads}")
    print(f"Expected writes:     {expected_writes}")

    random_generator = random.Random(RANDOM_SEED + concurrency)
    operations = []

    for _ in range(total_operations):
        source_id = random_generator.choice(node_ids)
        target_id = random_generator.choice(node_ids)
        if random_generator.random() < READ_RATIO:
            operation_type = "read"
        else:
            operation_type = "write"
        operations.append((operation_type, source_id, target_id))

    read_count = sum(1 for op, _, _ in operations if op == "read")
    write_count = sum(1 for op, _, _ in operations if op == "write")

    latencies = []
    completed = 0
    failed = 0

    start_time = time.perf_counter()

    with ThreadPoolExecutor(max_workers=concurrency) as executor:
        futures = [
            executor.submit(execute_operation, client, op, src, tgt)
            for op, src, tgt in operations
        ]
        for future in as_completed(futures):
            try:
                latency = future.result()
                latencies.append(latency)
                completed += 1
            except Exception as e:
                failed += 1
                print(f"Operation error: {e}")

    duration = time.perf_counter() - start_time
    throughput = completed / duration if duration > 0 else 0

    if latencies:
        mean_latency = sum(latencies) / len(latencies)
        min_latency = min(latencies)
        max_latency = max(latencies)
    else:
        mean_latency = min_latency = max_latency = 0

    print(f"Completed:    {completed}/{total_operations}")
    print(f"Failed:       {failed}")
    print(f"Actual mix:   {read_count} reads / {write_count} writes")
    print(f"Duration:     {duration:.4f} sec")
    print(f"Throughput:   {throughput:.4f} successful ops/sec")
    print(f"Mean latency: {mean_latency * 1000:.4f} ms")
    print(f"Min latency:  {min_latency * 1000:.4f} ms")
    print(f"Max latency:  {max_latency * 1000:.4f} ms")

    return {
        "concurrency": concurrency,
        "total_operations": total_operations,
        "completed": completed,
        "failed": failed,
        "reads": read_count,
        "writes": write_count,
        "duration_seconds": round(duration, 4),
        "throughput_ops_per_second": round(throughput, 4),
        "mean_latency_ms": round(mean_latency * 1000, 4),
        "min_latency_ms": round(min_latency * 1000, 4),
        "max_latency_ms": round(max_latency * 1000, 4)
    }


def cleanup_writes(client):
    print()
    print("Cleaning up benchmark writes...")
    graph = client.select_graph(GRAPH_NAME)
    try:
        graph.query("MATCH ()-[r:BENCHMARK_WRITE]->() DELETE r")
    except Exception as e:
        print(f"Cleanup notice: {e}")
    print("Benchmark writes cleaned up.")


def main():
    print("=" * 60)
    print("FalkorDB Mixed Concurrent Read/Write Benchmark")
    print("=" * 60)
    print()

    client = get_client()
    node_ids = load_node_ids()

    warmup(client, node_ids)

    results_list = []
    for concurrency in CONCURRENCY_LEVELS:
        res = run_workload(client, node_ids, concurrency)
        results_list.append(res)
        cleanup_writes(client)

    results = {
        "database": "FalkorDB",
        "configuration": {
            "random_seed": RANDOM_SEED,
            "concurrency_levels": CONCURRENCY_LEVELS,
            "operations_per_client": OPERATIONS_PER_CLIENT,
            "read_ratio": READ_RATIO,
            "write_ratio": WRITE_RATIO
        },
        "results": results_list
    }

    RESULTS_DIR.mkdir(exist_ok=True)
    with open(RESULT_FILE, "w", encoding="utf-8") as file:
        json.dump(results, file, indent=2)

    print()
    print("=" * 60)
    print("FALKORDB MIXED WORKLOAD COMPLETE")
    print("=" * 60)
    print(f"Results saved to: {RESULT_FILE}")
    for r in results_list:
        print(
            f"Concurrency {r['concurrency']:2d}: "
            f"{r['throughput_ops_per_second']:8.2f} ops/s "
            f"(mean latency: {r['mean_latency_ms']:.2f} ms)"
        )


if __name__ == "__main__":
    main()
