import csv
import json
import os
import random
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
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
RESULT_FILE = RESULTS_DIR / "arangodb_mixed_workload.json"

ARANGODB_HOST = os.getenv("ARANGODB_HOST", "http://127.0.0.1:8529")
ARANGODB_USERNAME = os.getenv("ARANGODB_USERNAME", "root")
ARANGODB_PASSWORD = os.getenv("ARANGODB_PASSWORD", "BenchmarkArango2026")
ARANGODB_DATABASE = "benchmark"

RANDOM_SEED = 42

CONCURRENCY_LEVELS = [1, 10, 40]
OPERATIONS_PER_CLIENT = 50

READ_RATIO = 0.80
WRITE_RATIO = 0.20

WARMUP_OPERATIONS = 10


def get_db():
    client = ArangoClient(hosts=ARANGODB_HOST)
    return client.db(ARANGODB_DATABASE, username=ARANGODB_USERNAME, password=ARANGODB_PASSWORD)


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


def execute_operation(db, operation_type, source_id, target_id):
    start = time.perf_counter()

    if operation_type == "read":
        cursor = db.aql.execute("FOR n IN Person FILTER n.id == @node_id RETURN n.id", bind_vars={"node_id": source_id})
        list(cursor)
    else:
        db.collection("benchmark_writes").insert({"_from": f"Person/{source_id}", "_to": f"Person/{target_id}"})

    elapsed = time.perf_counter() - start
    return elapsed


def warmup(db, node_ids):
    print(f"Warm-up: {WARMUP_OPERATIONS} operations...")
    random_generator = random.Random(RANDOM_SEED)
    for _ in range(WARMUP_OPERATIONS):
        source_id = random_generator.choice(node_ids)
        target_id = random_generator.choice(node_ids)
        execute_operation(db, "read", source_id, target_id)
    print("Warm-up complete.")


def run_workload(db, node_ids, concurrency):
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
            executor.submit(execute_operation, db, op, src, tgt)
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


def cleanup_writes(db):
    print()
    print("Cleaning up benchmark writes...")
    try:
        db.collection("benchmark_writes").truncate()
    except Exception as e:
        print(f"Cleanup notice: {e}")
    print("Benchmark writes cleaned up.")


def main():
    print("=" * 60)
    print("ArangoDB Mixed Concurrent Read/Write Benchmark")
    print("=" * 60)
    print()

    db = get_db()
    node_ids = load_node_ids()

    warmup(db, node_ids)

    results_list = []
    for concurrency in CONCURRENCY_LEVELS:
        res = run_workload(db, node_ids, concurrency)
        results_list.append(res)
        cleanup_writes(db)

    results = {
        "database": "ArangoDB",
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
    print("ARANGODB MIXED WORKLOAD COMPLETE")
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
