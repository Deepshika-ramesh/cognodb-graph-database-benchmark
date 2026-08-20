import csv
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
DATA_FILE = PROJECT_ROOT / "data" / "edges.csv"

load_dotenv(PROJECT_ROOT / ".env")

RESULTS_DIR = PROJECT_ROOT / "results"
RESULT_FILE = RESULTS_DIR / "arangodb_ingestion.json"

BATCH_SIZE = 2_000

ARANGODB_HOST = os.getenv("ARANGODB_HOST", "http://127.0.0.1:8529")
ARANGODB_USERNAME = os.getenv("ARANGODB_USERNAME", "root")
ARANGODB_PASSWORD = os.getenv("ARANGODB_PASSWORD", "BenchmarkArango2026")
ARANGODB_DATABASE = "benchmark"

if not DATA_FILE.exists():
    raise FileNotFoundError(f"Dataset not found: {DATA_FILE}")


def get_db():
    client = ArangoClient(hosts=ARANGODB_HOST)
    sys_db = client.db("_system", username=ARANGODB_USERNAME, password=ARANGODB_PASSWORD)
    if not sys_db.has_database(ARANGODB_DATABASE):
        sys_db.create_database(ARANGODB_DATABASE)
    return client.db(ARANGODB_DATABASE, username=ARANGODB_USERNAME, password=ARANGODB_PASSWORD)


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


def reset_and_create_schema(db):
    print("Resetting collections and graph...")
    if db.has_graph("benchmark_graph"):
        db.delete_graph("benchmark_graph", ignore_missing=True)
    if db.has_collection("Person"):
        db.delete_collection("Person", ignore_missing=True)
    if db.has_collection("knows"):
        db.delete_collection("knows", ignore_missing=True)
    if db.has_collection("benchmark_writes"):
        db.delete_collection("benchmark_writes", ignore_missing=True)

    print("Creating collections and indexes...")
    person_col = db.create_collection("Person")
    person_col.add_persistent_index(fields=["id"], unique=True)

    knows_col = db.create_collection("knows", edge=True)
    write_col = db.create_collection("benchmark_writes", edge=True)

    db.create_graph(
        "benchmark_graph",
        edge_definitions=[
            {"edge_collection": "knows", "from_vertex_collections": ["Person"], "to_vertex_collections": ["Person"]},
            {"edge_collection": "benchmark_writes", "from_vertex_collections": ["Person"], "to_vertex_collections": ["Person"]},
        ]
    )
    print("Schema ready.")


def load_nodes(db, nodes):
    print("Loading Person documents...")
    person_col = db.collection("Person")
    start = time.perf_counter()

    for i in range(0, len(nodes), BATCH_SIZE):
        batch = nodes[i:i + BATCH_SIZE]
        docs = [{"_key": str(n), "id": n} for n in batch]
        person_col.insert_many(docs)
        completed = min(i + BATCH_SIZE, len(nodes))
        print(f"\r  Nodes loaded: {completed:,}/{len(nodes):,}", end="", flush=True)

    elapsed = time.perf_counter() - start
    print()
    return elapsed


def load_relationships(db, edges):
    print("Loading knows edges...")
    knows_col = db.collection("knows")
    start = time.perf_counter()

    for i in range(0, len(edges), BATCH_SIZE):
        batch = edges[i:i + BATCH_SIZE]
        docs = [{"_from": f"Person/{s}", "_to": f"Person/{t}"} for s, t in batch]
        knows_col.insert_many(docs)
        completed = min(i + BATCH_SIZE, len(edges))
        print(f"\r  Relationships loaded: {completed:,}/{len(edges):,}", end="", flush=True)

    elapsed = time.perf_counter() - start
    print()
    return elapsed


def validate_database(db, expected_nodes, expected_edges):
    print("Validating loaded dataset...")
    node_count = db.collection("Person").count()
    edge_count = db.collection("knows").count()

    print(f"  Nodes:         {node_count:,} (expected {expected_nodes:,})")
    print(f"  Relationships: {edge_count:,} (expected {expected_edges:,})")

    nodes_match = (node_count == expected_nodes)
    edges_match = (edge_count == expected_edges)

    return {
        "nodes": node_count,
        "relationships": edge_count,
        "nodes_match": nodes_match,
        "relationships_match": edges_match
    }


def main():
    print("=" * 60)
    print("ArangoDB Ingestion Benchmark")
    print("=" * 60)
    print(f"Target host: {ARANGODB_HOST}")
    print(f"Batch size:  {BATCH_SIZE:,}\n")

    db = get_db()
    nodes, edges = read_edges()
    print()

    reset_and_create_schema(db)
    print()

    node_time = load_nodes(db, nodes)
    print(f"Node load time: {node_time:.4f} seconds\n")

    rel_time = load_relationships(db, edges)
    print(f"Relationship load time: {rel_time:.4f} seconds\n")

    total_time = node_time + rel_time
    print(f"Total ingestion time: {total_time:.4f} seconds\n")

    validation = validate_database(db, len(nodes), len(edges))
    print()

    nodes_per_sec = len(nodes) / node_time if node_time > 0 else 0
    rels_per_sec = len(edges) / rel_time if rel_time > 0 else 0
    overall_nodes_per_sec = len(nodes) / total_time if total_time > 0 else 0
    overall_rels_per_sec = len(edges) / total_time if total_time > 0 else 0

    results = {
        "database": "ArangoDB",
        "dataset": {
            "nodes": len(nodes),
            "relationships": len(edges)
        },
        "configuration": {
            "host": ARANGODB_HOST,
            "batch_size": BATCH_SIZE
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
    print("ARANGODB INGESTION BENCHMARK COMPLETE")
    print("=" * 60)
    print(f"Results saved to: {RESULT_FILE}")
    print(f"Nodes throughput:         {nodes_per_sec:,.2f} nodes/sec")
    print(f"Relationships throughput: {rels_per_sec:,.2f} rels/sec")
    print(f"Total time:               {total_time:.4f} s")


if __name__ == "__main__":
    main()
