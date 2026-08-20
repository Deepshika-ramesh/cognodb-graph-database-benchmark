import csv
import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase

# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = PROJECT_ROOT / "data" / "edges.csv"

load_dotenv(PROJECT_ROOT / ".env")

RESULTS_DIR = PROJECT_ROOT / "results"
RESULT_FILE = RESULTS_DIR / "memgraph_ingestion.json"

BATCH_SIZE = 2_000

MEMGRAPH_URI = os.getenv("MEMGRAPH_URI", "bolt://127.0.0.1:7687")
if MEMGRAPH_URI.startswith("bolt+s://"):
    MEMGRAPH_URI = MEMGRAPH_URI.replace("bolt+s://", "bolt+ssc://")
elif MEMGRAPH_URI.startswith("neo4j+s://"):
    MEMGRAPH_URI = MEMGRAPH_URI.replace("neo4j+s://", "neo4j+ssc://")

MEMGRAPH_USERNAME = os.getenv("MEMGRAPH_USERNAME", "")
MEMGRAPH_PASSWORD = os.getenv("MEMGRAPH_PASSWORD", "")

# ---------------------------------------------------------
# Validation
# ---------------------------------------------------------

if not DATA_FILE.exists():
    raise FileNotFoundError(f"Dataset not found: {DATA_FILE}")


# ---------------------------------------------------------
# Dataset loading
# ---------------------------------------------------------

def read_edges():
    """
    Read the benchmark CSV.

    Returns:
        nodes -> sorted list of unique node IDs
        edges -> list of (source, target)
    """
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


# ---------------------------------------------------------
# Database reset
# ---------------------------------------------------------

def reset_database(driver):
    """
    Remove all existing nodes and relationships.
    """
    print("Resetting Memgraph database...")
    with driver.session() as session:
        result = session.run("MATCH (n) DETACH DELETE n")
        result.consume()
    print("Database reset complete.")


# ---------------------------------------------------------
# Schema / Indexing
# ---------------------------------------------------------

def create_schema(driver):
    """
    Create index/constraint on Person.id in Memgraph.
    """
    print("Creating schema/index...")
    with driver.session() as session:
        # Memgraph supports CREATE INDEX ON :Person(id)
        try:
            session.run("CREATE INDEX ON :Person(id);").consume()
            print("Index on :Person(id) created.")
        except Exception as e:
            print(f"Index creation notice: {e}")

        # Also try constraint
        try:
            session.run("CREATE CONSTRAINT ON (p:Person) ASSERT p.id IS UNIQUE;").consume()
            print("Unique constraint on (p:Person) ASSERT p.id IS UNIQUE created.")
        except Exception as e:
            print(f"Constraint notice: {e}")

    print("Schema ready.")


# ---------------------------------------------------------
# Node ingestion
# ---------------------------------------------------------

def load_nodes(driver, nodes):
    """
    Insert Person nodes in batches.
    """
    print("Loading nodes...")

    query = """
    UNWIND $nodes AS node_id
    CREATE (:Person {id: node_id})
    """

    start = time.perf_counter()

    with driver.session() as session:
        for i in range(0, len(nodes), BATCH_SIZE):
            batch = nodes[i:i + BATCH_SIZE]
            result = session.run(query, nodes=batch)
            result.consume()

            completed = min(i + BATCH_SIZE, len(nodes))
            print(
                f"\r  Nodes loaded: {completed:,}/{len(nodes):,}",
                end="",
                flush=True
            )

    elapsed = time.perf_counter() - start
    print()
    return elapsed


# ---------------------------------------------------------
# Relationship ingestion
# ---------------------------------------------------------

def load_relationships(driver, edges):
    """
    Insert KNOWS relationships in batches.
    """
    print("Loading relationships...")

    query = """
    UNWIND $edges AS edge
    MATCH (source:Person {id: edge.source})
    MATCH (target:Person {id: edge.target})
    CREATE (source)-[:KNOWS]->(target)
    """

    start = time.perf_counter()

    with driver.session() as session:
        for i in range(0, len(edges), BATCH_SIZE):
            batch = edges[i:i + BATCH_SIZE]
            formatted_batch = [
                {"source": source, "target": target}
                for source, target in batch
            ]
            result = session.run(query, edges=formatted_batch)
            result.consume()

            completed = min(i + BATCH_SIZE, len(edges))
            print(
                f"\r  Relationships loaded: {completed:,}/{len(edges):,}",
                end="",
                flush=True
            )

    elapsed = time.perf_counter() - start
    print()
    return elapsed


# ---------------------------------------------------------
# Validation
# ---------------------------------------------------------

def validate_database(driver, expected_nodes, expected_edges):
    """
    Verify loaded counts.
    """
    print("Validating loaded dataset...")

    with driver.session() as session:
        node_result = session.run("MATCH (n:Person) RETURN count(n) AS count")
        node_count = node_result.single()["count"]

        edge_result = session.run("MATCH ()-[r:KNOWS]->() RETURN count(r) AS count")
        edge_count = edge_result.single()["count"]

    print("Validation results:")
    print(f"  Nodes:         {node_count:,} (expected {expected_nodes:,})")
    print(f"  Relationships: {edge_count:,} (expected {expected_edges:,})")

    nodes_match = (node_count == expected_nodes)
    edges_match = (edge_count == expected_edges)

    if not nodes_match or not edges_match:
        print("WARNING: Dataset count mismatch detected!")

    return {
        "nodes": node_count,
        "relationships": edge_count,
        "nodes_match": nodes_match,
        "relationships_match": edges_match
    }


# ---------------------------------------------------------
# Main
# ---------------------------------------------------------

def main():
    print("=" * 60)
    print("Memgraph Ingestion Benchmark")
    print("=" * 60)
    print()
    print(f"Target URI: {MEMGRAPH_URI}")
    print(f"Batch size: {BATCH_SIZE:,}")
    print()

    auth = (MEMGRAPH_USERNAME, MEMGRAPH_PASSWORD) if MEMGRAPH_PASSWORD else None
    driver = GraphDatabase.driver(MEMGRAPH_URI, auth=auth)

    try:
        print("Checking connectivity...")
        driver.verify_connectivity()
        print("Connected to Memgraph successfully.\n")

        nodes, edges = read_edges()
        print()

        reset_database(driver)
        print()

        create_schema(driver)
        print()

        node_time = load_nodes(driver, nodes)
        print(f"Node load time: {node_time:.4f} seconds")
        print()

        rel_time = load_relationships(driver, edges)
        print(f"Relationship load time: {rel_time:.4f} seconds")
        print()

        total_time = node_time + rel_time
        print(f"Total ingestion time: {total_time:.4f} seconds")
        print()

        validation = validate_database(driver, len(nodes), len(edges))
        print()

        nodes_per_sec = len(nodes) / node_time if node_time > 0 else 0
        rels_per_sec = len(edges) / rel_time if rel_time > 0 else 0
        overall_nodes_per_sec = len(nodes) / total_time if total_time > 0 else 0
        overall_rels_per_sec = len(edges) / total_time if total_time > 0 else 0

        results = {
            "database": "Memgraph",
            "dataset": {
                "nodes": len(nodes),
                "relationships": len(edges)
            },
            "configuration": {
                "batch_size": BATCH_SIZE,
                "uri": MEMGRAPH_URI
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
        print("MEMGRAPH INGESTION BENCHMARK COMPLETE")
        print("=" * 60)
        print(f"Results saved to: {RESULT_FILE}")
        print(f"Nodes throughput:         {nodes_per_sec:,.2f} nodes/sec")
        print(f"Relationships throughput: {rels_per_sec:,.2f} rels/sec")
        print(f"Total time:               {total_time:.4f} s")

    finally:
        driver.close()


if __name__ == "__main__":
    main()
