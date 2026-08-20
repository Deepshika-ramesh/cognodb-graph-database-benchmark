import csv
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
DATA_FILE = PROJECT_ROOT / "data" / "edges.csv"

load_dotenv(PROJECT_ROOT / ".env")

RESULTS_DIR = PROJECT_ROOT / "results"
RESULT_FILE = RESULTS_DIR / "falkordb_ingestion.json"

BATCH_SIZE = 2_000

FALKORDB_HOST = os.getenv("FALKORDB_HOST", "127.0.0.1")
FALKORDB_PORT = int(os.getenv("FALKORDB_PORT", "6379"))
FALKORDB_PASSWORD = os.getenv("FALKORDB_PASSWORD", None)
FALKORDB_USERNAME = os.getenv("FALKORDB_USERNAME", None)
FALKORDB_SSL = os.getenv("FALKORDB_SSL", "false").lower() in ["true", "1", "yes"]

GRAPH_NAME = "benchmark"

if not DATA_FILE.exists():
    raise FileNotFoundError(f"Dataset not found: {DATA_FILE}")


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


def reset_database(graph):
    print("Resetting FalkorDB benchmark graph...")
    try:
        graph.delete()
    except Exception as e:
        print(f"Notice during graph reset: {e}")
    print("Database reset complete.")


def create_schema(graph):
    print("Creating schema/indices...")
    try:
        graph.query("CREATE INDEX ON :Person(id)")
    except Exception as e:
        print(f"Index creation notice: {e}")
    print("Schema ready.")


def load_nodes(graph, nodes):
    print("Loading nodes...")
    query = "UNWIND $nodes AS node_id CREATE (:Person {id: node_id})"
    start = time.perf_counter()

    for i in range(0, len(nodes), BATCH_SIZE):
        batch = nodes[i:i + BATCH_SIZE]
        graph.query(query, {"nodes": batch})
        completed = min(i + BATCH_SIZE, len(nodes))
        print(f"\r  Nodes loaded: {completed:,}/{len(nodes):,}", end="", flush=True)

    elapsed = time.perf_counter() - start
    print()
    return elapsed


def load_relationships(graph, edges):
    print("Loading relationships...")
    query = """
    UNWIND $edges AS edge
    MATCH (source:Person {id: edge.source})
    MATCH (target:Person {id: edge.target})
    CREATE (source)-[:KNOWS]->(target)
    """
    start = time.perf_counter()

    for i in range(0, len(edges), BATCH_SIZE):
        batch = edges[i:i + BATCH_SIZE]
        formatted = [{"source": s, "target": t} for s, t in batch]
        graph.query(query, {"edges": formatted})
        completed = min(i + BATCH_SIZE, len(edges))
        print(f"\r  Relationships loaded: {completed:,}/{len(edges):,}", end="", flush=True)

    elapsed = time.perf_counter() - start
    print()
    return elapsed


def validate_database(graph, expected_nodes, expected_edges):
    print("Validating loaded dataset...")
    node_res = graph.query("MATCH (n:Person) RETURN count(n) AS count").result_set[0][0]
    edge_res = graph.query("MATCH ()-[r:KNOWS]->() RETURN count(r) AS count").result_set[0][0]

    print(f"  Nodes:         {node_res:,} (expected {expected_nodes:,})")
    print(f"  Relationships: {edge_res:,} (expected {expected_edges:,})")

    nodes_match = (node_res == expected_nodes)
    edges_match = (edge_res == expected_edges)

    return {
        "nodes": node_res,
        "relationships": edge_res,
        "nodes_match": nodes_match,
        "relationships_match": edges_match
    }


def main():
    print("=" * 60)
    print("FalkorDB Ingestion Benchmark")
    print("=" * 60)
    print(f"Target: {FALKORDB_HOST}:{FALKORDB_PORT} (SSL={FALKORDB_SSL})")
    print(f"Batch size: {BATCH_SIZE:,}\n")

    client = get_client()
    graph = client.select_graph(GRAPH_NAME)

    nodes, edges = read_edges()
    print()

    reset_database(graph)
    print()

    create_schema(graph)
    print()

    node_time = load_nodes(graph, nodes)
    print(f"Node load time: {node_time:.4f} seconds\n")

    rel_time = load_relationships(graph, edges)
    print(f"Relationship load time: {rel_time:.4f} seconds\n")

    total_time = node_time + rel_time
    print(f"Total ingestion time: {total_time:.4f} seconds\n")

    validation = validate_database(graph, len(nodes), len(edges))
    print()

    nodes_per_sec = len(nodes) / node_time if node_time > 0 else 0
    rels_per_sec = len(edges) / rel_time if rel_time > 0 else 0
    overall_nodes_per_sec = len(nodes) / total_time if total_time > 0 else 0
    overall_rels_per_sec = len(edges) / total_time if total_time > 0 else 0

    results = {
        "database": "FalkorDB",
        "dataset": {
            "nodes": len(nodes),
            "relationships": len(edges)
        },
        "configuration": {
            "host": FALKORDB_HOST,
            "port": FALKORDB_PORT,
            "ssl": FALKORDB_SSL,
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
    print("FALKORDB INGESTION BENCHMARK COMPLETE")
    print("=" * 60)
    print(f"Results saved to: {RESULT_FILE}")
    print(f"Nodes throughput:         {nodes_per_sec:,.2f} nodes/sec")
    print(f"Relationships throughput: {rels_per_sec:,.2f} rels/sec")
    print(f"Total time:               {total_time:.4f} s")


if __name__ == "__main__":
    main()
