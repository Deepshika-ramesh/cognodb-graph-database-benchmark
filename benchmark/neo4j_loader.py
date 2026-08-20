import csv
import json
import os
import time
from pathlib import Path

from neo4j import GraphDatabase


# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = PROJECT_ROOT / "data" / "edges.csv"

RESULTS_DIR = PROJECT_ROOT / "results"
RESULT_FILE = RESULTS_DIR / "neo4j_ingestion.json"

BATCH_SIZE = 2_000

NEO4J_URI = os.getenv(
    "NEO4J_URI",
    "bolt://127.0.0.1:7687"
)

NEO4J_USERNAME = os.getenv(
    "NEO4J_USERNAME",
    "neo4j"
)

NEO4J_PASSWORD = os.getenv(
    "NEO4J_PASSWORD",
    "BenchmarkNeo4j2026"
)


# ---------------------------------------------------------
# Validation
# ---------------------------------------------------------

if not DATA_FILE.exists():
    raise FileNotFoundError(
        f"Dataset not found: {DATA_FILE}"
    )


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

    with open(
        DATA_FILE,
        "r",
        encoding="utf-8",
        newline=""
    ) as file:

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

    print("Resetting Neo4j database...")

    with driver.session() as session:

        result = session.run(
            "MATCH (n) DETACH DELETE n"
        )

        result.consume()

    print("Database reset complete.")


# ---------------------------------------------------------
# Schema
# ---------------------------------------------------------

def create_schema(driver):
    """
    Create uniqueness constraint on Person.id.

    This also creates the index required for efficient
    relationship endpoint matching.
    """

    print("Creating schema...")

    with driver.session() as session:

        session.run(
            """
            CREATE CONSTRAINT person_id_unique
            IF NOT EXISTS
            FOR (p:Person)
            REQUIRE p.id IS UNIQUE
            """
        ).consume()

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

        for i in range(
            0,
            len(nodes),
            BATCH_SIZE
        ):

            batch = nodes[
                i:i + BATCH_SIZE
            ]

            result = session.run(
                query,
                nodes=batch
            )

            result.consume()

            completed = min(
                i + BATCH_SIZE,
                len(nodes)
            )

            print(
                f"\r  Nodes loaded: "
                f"{completed:,}/{len(nodes):,}",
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

        for i in range(
            0,
            len(edges),
            BATCH_SIZE
        ):

            batch = edges[
                i:i + BATCH_SIZE
            ]

            formatted_batch = [
                {
                    "source": source,
                    "target": target
                }
                for source, target in batch
            ]

            result = session.run(
                query,
                edges=formatted_batch
            )

            result.consume()

            completed = min(
                i + BATCH_SIZE,
                len(edges)
            )

            print(
                f"\r  Relationships loaded: "
                f"{completed:,}/{len(edges):,}",
                end="",
                flush=True
            )

    elapsed = time.perf_counter() - start

    print()

    return elapsed


# ---------------------------------------------------------
# Validation
# ---------------------------------------------------------

def validate_database(driver):
    """
    Confirm node and relationship counts.
    """

    print("Validating Neo4j database...")

    with driver.session() as session:

        node_result = session.run(
            """
            MATCH (n:Person)
            RETURN count(n) AS count
            """
        )

        node_count = node_result.single()["count"]

        relationship_result = session.run(
            """
            MATCH ()-[r:KNOWS]->()
            RETURN count(r) AS count
            """
        )

        relationship_count = (
            relationship_result.single()["count"]
        )

    print(
        f"  Database nodes:         "
        f"{node_count:,}"
    )

    print(
        f"  Database relationships: "
        f"{relationship_count:,}"
    )

    return node_count, relationship_count


# ---------------------------------------------------------
# Main benchmark
# ---------------------------------------------------------

def main():

    print("=" * 60)
    print("Neo4j Ingestion Benchmark")
    print("=" * 60)

    nodes, edges = read_edges()

    driver = GraphDatabase.driver(
        NEO4J_URI,
        auth=(
            NEO4J_USERNAME,
            NEO4J_PASSWORD
        )
    )

    try:

        # -------------------------------------------------
        # Connectivity
        # -------------------------------------------------

        print("\nChecking connectivity...")

        driver.verify_connectivity()

        print(
            "Connected to Neo4j successfully."
        )

        # -------------------------------------------------
        # Reset
        # -------------------------------------------------

        reset_database(driver)

        # -------------------------------------------------
        # Schema
        # -------------------------------------------------

        create_schema(driver)

        # -------------------------------------------------
        # Benchmark
        # -------------------------------------------------

        print(
            "\nStarting ingestion benchmark..."
        )

        print(
            f"Batch size: {BATCH_SIZE:,}"
        )

        print()

        benchmark_start = time.perf_counter()

        node_time = load_nodes(
            driver,
            nodes
        )

        relationship_time = load_relationships(
            driver,
            edges
        )

        total_time = (
            time.perf_counter()
            - benchmark_start
        )

        # -------------------------------------------------
        # Validation
        # -------------------------------------------------

        node_count, relationship_count = (
            validate_database(driver)
        )

        # -------------------------------------------------
        # Throughput
        # -------------------------------------------------

        nodes_per_second = (
            node_count / node_time
            if node_time > 0
            else 0
        )

        relationships_per_second = (
            relationship_count
            / relationship_time
            if relationship_time > 0
            else 0
        )

        total_nodes_per_second = (
            node_count / total_time
            if total_time > 0
            else 0
        )

        total_relationships_per_second = (
            relationship_count / total_time
            if total_time > 0
            else 0
        )

        # -------------------------------------------------
        # Results
        # -------------------------------------------------

        results = {

            "database": "Neo4j",

            "dataset": {
                "nodes": len(nodes),
                "relationships": len(edges)
            },

            "configuration": {
                "batch_size": BATCH_SIZE,
                "uri": NEO4J_URI
            },

            "timing_seconds": {
                "node_load": round(
                    node_time,
                    4
                ),
                "relationship_load": round(
                    relationship_time,
                    4
                ),
                "total_ingestion": round(
                    total_time,
                    4
                )
            },

            "throughput": {

                "nodes_per_second": round(
                    nodes_per_second,
                    2
                ),

                "relationships_per_second": round(
                    relationships_per_second,
                    2
                ),

                "overall_nodes_per_second": round(
                    total_nodes_per_second,
                    2
                ),

                "overall_relationships_per_second": round(
                    total_relationships_per_second,
                    2
                )
            },

            "validation": {

                "nodes": node_count,

                "relationships": relationship_count,

                "nodes_match": (
                    node_count == len(nodes)
                ),

                "relationships_match": (
                    relationship_count == len(edges)
                )
            }
        }

        # -------------------------------------------------
        # Save results
        # -------------------------------------------------

        RESULTS_DIR.mkdir(
            exist_ok=True
        )

        with open(
            RESULT_FILE,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                results,
                file,
                indent=2
            )

        # -------------------------------------------------
        # Display
        # -------------------------------------------------

        print()

        print("=" * 60)
        print("NEO4J INGESTION BENCHMARK RESULTS")
        print("=" * 60)

        print(
            f"Nodes:                    "
            f"{node_count:,}"
        )

        print(
            f"Relationships:            "
            f"{relationship_count:,}"
        )

        print(
            f"Node load time:            "
            f"{node_time:.4f} sec"
        )

        print(
            f"Relationship load time:    "
            f"{relationship_time:.4f} sec"
        )

        print(
            f"Total ingestion time:      "
            f"{total_time:.4f} sec"
        )

        print(
            f"Nodes/sec:                 "
            f"{nodes_per_second:,.2f}"
        )

        print(
            f"Relationships/sec:         "
            f"{relationships_per_second:,.2f}"
        )

        print()

        print(
            f"Results saved to: "
            f"{RESULT_FILE}"
        )

    finally:

        driver.close()


# ---------------------------------------------------------
# Entry point
# ---------------------------------------------------------

if __name__ == "__main__":
    main()