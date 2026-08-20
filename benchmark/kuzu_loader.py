import csv
import json
import os
import shutil
import time
from pathlib import Path

import kuzu
import pandas as pd

# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = PROJECT_ROOT / "data" / "edges.csv"
KUZU_DB_PATH = PROJECT_ROOT / "data" / "kuzu_benchmark_db"

RESULTS_DIR = PROJECT_ROOT / "results"
RESULT_FILE = RESULTS_DIR / "kuzu_ingestion.json"

if not DATA_FILE.exists():
    raise FileNotFoundError(f"Dataset not found: {DATA_FILE}")


def read_edges():
    edges = []
    nodes = set()

    print(f"Reading dataset: {DATA_FILE}")

    with open(DATA_FILE, "r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        for row in reader:
            source = int(row["source"])
            target = int(row["target"])
            edges.append((source, target))
            nodes.add(source)
            nodes.add(target)

    print("Dataset loaded:")
    print(f"  Nodes:         {len(nodes):,}")
    print(f"  Relationships: {len(edges):,}")

    return sorted(nodes), edges


def reset_and_init_db():
    print("Resetting Kùzu database...")
    if KUZU_DB_PATH.exists():
        if KUZU_DB_PATH.is_dir():
            shutil.rmtree(KUZU_DB_PATH, ignore_errors=True)
        else:
            KUZU_DB_PATH.unlink()

    db = kuzu.Database(str(KUZU_DB_PATH))
    conn = kuzu.Connection(db)

    print("Creating schema...")
    conn.execute("CREATE NODE TABLE Person(id INT64, PRIMARY KEY(id));")
    conn.execute("CREATE REL TABLE KNOWS(FROM Person TO Person);")
    conn.execute("CREATE REL TABLE BENCHMARK_WRITE(FROM Person TO Person);")
    print("Schema ready.")
    return db, conn


def load_nodes(conn, nodes):
    print("Loading nodes into Kùzu...")
    start = time.perf_counter()

    nodes_df = pd.DataFrame({"id": nodes})
    conn.execute("COPY Person FROM nodes_df;")

    elapsed = time.perf_counter() - start
    print(f"  Loaded {len(nodes):,} nodes in {elapsed:.4f}s")
    return elapsed


def load_relationships(conn, edges):
    print("Loading relationships into Kùzu...")
    start = time.perf_counter()

    edges_df = pd.DataFrame(edges, columns=["source", "target"])
    conn.execute("COPY KNOWS FROM edges_df;")

    elapsed = time.perf_counter() - start
    print(f"  Loaded {len(edges):,} relationships in {elapsed:.4f}s")
    return elapsed


def validate_database(conn, expected_nodes, expected_edges):
    print("Validating loaded dataset...")
    res_nodes = conn.execute("MATCH (n:Person) RETURN count(n) AS count;").get_next()[0]
    res_edges = conn.execute("MATCH ()-[r:KNOWS]->() RETURN count(r) AS count;").get_next()[0]

    print("Validation results:")
    print(f"  Nodes:         {res_nodes:,} (expected {expected_nodes:,})")
    print(f"  Relationships: {res_edges:,} (expected {expected_edges:,})")

    nodes_match = (res_nodes == expected_nodes)
    edges_match = (res_edges == expected_edges)

    return {
        "nodes": res_nodes,
        "relationships": res_edges,
        "nodes_match": nodes_match,
        "relationships_match": edges_match
    }


def main():
    print("=" * 60)
    print("Kùzu Ingestion Benchmark")
    print("=" * 60)
    print()

    nodes, edges = read_edges()
    print()

    db, conn = reset_and_init_db()
    print()

    node_time = load_nodes(conn, nodes)
    print(f"Node load time: {node_time:.4f} seconds\n")

    rel_time = load_relationships(conn, edges)
    print(f"Relationship load time: {rel_time:.4f} seconds\n")

    total_time = node_time + rel_time
    print(f"Total ingestion time: {total_time:.4f} seconds\n")

    validation = validate_database(conn, len(nodes), len(edges))
    print()

    nodes_per_sec = len(nodes) / node_time if node_time > 0 else 0
    rels_per_sec = len(edges) / rel_time if rel_time > 0 else 0
    overall_nodes_per_sec = len(nodes) / total_time if total_time > 0 else 0
    overall_rels_per_sec = len(edges) / total_time if total_time > 0 else 0

    results = {
        "database": "Kùzu",
        "dataset": {
            "nodes": len(nodes),
            "relationships": len(edges)
        },
        "configuration": {
            "engine": "Kùzu In-Process Graph Database",
            "storage_path": str(KUZU_DB_PATH)
        },
        "timing_seconds": {
            "node_load": round(node_time, 4),
            "relationship_load": round(rel_time, 4),
            "total_ingestion": round(total_time, 4)
        },
        "throughput": {
            "nodes_per_second": round(nodes_per_sec, 2),
            "relationships_per_second": round(rels_per_sec, 2),
            "overall_nodes_per_second": round(overall_nodes_per_sec, 2),
            "overall_relationships_per_second": round(overall_rels_per_sec, 2)
        },
        "validation": validation
    }

    RESULTS_DIR.mkdir(exist_ok=True)
    with open(RESULT_FILE, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    print("=" * 60)
    print("KÙZU INGESTION BENCHMARK COMPLETE")
    print("=" * 60)
    print(f"Results saved to: {RESULT_FILE}")
    print(f"Nodes throughput:         {nodes_per_sec:,.2f} nodes/sec")
    print(f"Relationships throughput: {rels_per_sec:,.2f} rels/sec")
    print(f"Total time:               {total_time:.4f} s")


if __name__ == "__main__":
    main()
