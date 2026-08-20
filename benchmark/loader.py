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
RESULTS_DIR = PROJECT_ROOT / "results"
RESULT_FILE = RESULTS_DIR / "cognodb_ingestion.json"

BATCH_SIZE = 2_000

load_dotenv(PROJECT_ROOT / ".env")

URI = os.getenv("COGNODB_URI")
USERNAME = os.getenv("COGNODB_USERNAME")
PASSWORD = os.getenv("COGNODB_PASSWORD")


# ---------------------------------------------------------
# Validation
# ---------------------------------------------------------

if not URI:
    raise RuntimeError("COGNODB_URI is not set")

if not USERNAME:
    raise RuntimeError("COGNODB_USERNAME is not set")

if not PASSWORD:
    raise RuntimeError("COGNODB_PASSWORD is not set")

if not DATA_FILE.exists():
    raise FileNotFoundError(
        f"Dataset not found: {DATA_FILE}"
    )


# ---------------------------------------------------------
# Database helpers
# ---------------------------------------------------------

def reset_database(driver):
    """
    Remove all existing benchmark data.

    Every ingestion run starts from an empty database,
    preventing previous runs from contaminating results.
    """

    print("Resetting benchmark database...")

    query = """
    MATCH (n)
    DETACH DELETE n
    """

    with driver.session() as session:
        result = session.run(query)
        result.consume()

    print("Database reset complete.")


def create_schema(driver):
    """
    Create the uniqueness constraint required for Person nodes.
    """

    print("Creating schema...")

    query = """
    CREATE CONSTRAINT person_id_unique IF NOT EXISTS
    FOR (p:Person)
    REQUIRE p.id IS UNIQUE
    """

    with driver.session() as session:
        result = session.run(query)
        result.consume()

    print("Schema ready.")


# ---------------------------------------------------------
# Dataset loading
# ---------------------------------------------------------

def read_edges():
    """
    Read the benchmark CSV and return:

        nodes -> sorted list of unique node IDs
        edges -> list of (source, target)

    CSV parsing happens before the benchmark timer so that
    local file-reading time is not included in DB ingestion.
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

            result = session.run(
                query,
                nodes=batch
            )

            # Consume the result so the transaction completes.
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

        for i in range(0, len(edges), BATCH_SIZE):

            batch = edges[i:i + BATCH_SIZE]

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

            # Consume the result so the transaction completes.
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
    Confirm that the expected number of nodes and
    relationships exist after ingestion.
    """

    print("Validating database...")

    with driver.session() as session:

        node_result = session.run(
            """
            MATCH (n:Person)
            RETURN count(n) AS count
            """
        )

        node_record = node_result.single()

        if node_record is None:
            raise RuntimeError(
                "Node validation query returned no result."
            )

        node_count = node_record["count"]

        relationship_result = session.run(
            """
            MATCH ()-[r:KNOWS]->()
            RETURN count(r) AS count
            """
        )

        relationship_record = relationship_result.single()

        if relationship_record is None:
            raise RuntimeError(
                "Relationship validation query returned no result."
            )

        relationship_count = relationship_record["count"]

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
    print("CognoDB Ingestion Benchmark")
    print("=" * 60)

    # -----------------------------------------------------
    # Read dataset
    # -----------------------------------------------------

    nodes, edges = read_edges()

    # -----------------------------------------------------
    # Create driver
    # -----------------------------------------------------

    driver = GraphDatabase.driver(
        URI,
        auth=(USERNAME, PASSWORD)
    )

    try:

        # -------------------------------------------------
        # Connectivity
        # -------------------------------------------------

        print("\nChecking connectivity...")

        driver.verify_connectivity()

        print("Connected to CognoDB successfully.")

        # -------------------------------------------------
        # Reset database
        # -------------------------------------------------

        reset_database(driver)

        # -------------------------------------------------
        # Create schema
        # -------------------------------------------------

        create_schema(driver)

        # -------------------------------------------------
        # Start benchmark
        # -------------------------------------------------

        print("\nStarting ingestion benchmark...")
        print(f"Batch size: {BATCH_SIZE:,}")
        print()

        benchmark_start = time.perf_counter()

        # -------------------------------------------------
        # Load nodes
        # -------------------------------------------------

        node_time = load_nodes(
            driver,
            nodes
        )

        # -------------------------------------------------
        # Load relationships
        # -------------------------------------------------

        relationship_time = load_relationships(
            driver,
            edges
        )

        # -------------------------------------------------
        # Total ingestion time
        # -------------------------------------------------

        total_time = (
            time.perf_counter()
            - benchmark_start
        )

        # -------------------------------------------------
        # Validate after benchmark timing
        # -------------------------------------------------

        node_count, relationship_count = (
            validate_database(driver)
        )

        # -------------------------------------------------
        # Calculate throughput
        # -------------------------------------------------

        nodes_per_second = (
            node_count / node_time
            if node_time > 0
            else 0
        )

        relationships_per_second = (
            relationship_count / relationship_time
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
        # Build results
        # -------------------------------------------------

        results = {

            "database": "CognoDB",

            "dataset": {
                "nodes": len(nodes),
                "relationships": len(edges)
            },

            "configuration": {
                "batch_size": BATCH_SIZE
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
        # Print results
        # -------------------------------------------------

        print()

        print("=" * 60)
        print("INGESTION BENCHMARK RESULTS")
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