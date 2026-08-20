import json
import os
import random
import statistics
import time
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase


# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent

RESULTS_DIR = PROJECT_ROOT / "results"
RESULT_FILE = RESULTS_DIR / "cognodb_lookup_benchmark.json"

load_dotenv(PROJECT_ROOT / ".env")

URI = os.getenv("COGNODB_URI")
USERNAME = os.getenv("COGNODB_USERNAME")
PASSWORD = os.getenv("COGNODB_PASSWORD")


# Benchmark configuration
WARMUP_ITERATIONS = 20
MEASURED_ITERATIONS = 100

RANDOM_SEED = 42

# Number of lookup IDs to use.
LOOKUP_NODE_COUNT = 100


# ---------------------------------------------------------
# Validation
# ---------------------------------------------------------

if not URI:
    raise RuntimeError("COGNODB_URI is not set")

if not USERNAME:
    raise RuntimeError("COGNODB_USERNAME is not set")

if not PASSWORD:
    raise RuntimeError("COGNODB_PASSWORD is not set")


# ---------------------------------------------------------
# Query definitions
# ---------------------------------------------------------

# ---------------------------------------------------------
# 1. Indexed point lookup
# ---------------------------------------------------------
#
# Person.id is backed by the uniqueness constraint created
# during ingestion:
#
# CREATE CONSTRAINT person_id_unique IF NOT EXISTS
# FOR (p:Person)
# REQUIRE p.id IS UNIQUE
#
# Therefore this workload tests lookup using the indexed
# unique property.
#
# ---------------------------------------------------------

POINT_LOOKUP_QUERY = """
    MATCH (p:Person {id: $lookup_id})
    RETURN p.id AS id
"""


# ---------------------------------------------------------
# 2. Non-indexed filtered lookup
# ---------------------------------------------------------
#
# This deliberately does NOT use the indexed id property.
#
# We use a property expression based on the id itself:
#
# toInteger(p.id) % 100 = $bucket
#
# This forces the database to evaluate a filter over Person
# nodes rather than performing an equality lookup on the
# indexed id property.
#
# The query returns only a count so that result transfer
# doesn't dominate the measurement.
#
# ---------------------------------------------------------

FILTERED_LOOKUP_QUERY = """
    MATCH (p:Person)
    WHERE p.id % 100 = $bucket
    RETURN count(p) AS result
"""


# ---------------------------------------------------------
# 3. Label scan / filtered lookup
# ---------------------------------------------------------
#
# This provides an additional baseline showing what happens
# when the database has to examine Person nodes without using
# the indexed id equality lookup.
#
# ---------------------------------------------------------

LABEL_FILTER_QUERY = """
    MATCH (p:Person)
    WHERE p.id >= $lower_bound
      AND p.id <= $upper_bound
    RETURN count(p) AS result
"""


# ---------------------------------------------------------
# Percentile calculation
# ---------------------------------------------------------

def percentile(values, percentile_value):
    """
    Calculate a percentile using linear interpolation.
    """

    if not values:
        return 0.0

    sorted_values = sorted(values)

    if len(sorted_values) == 1:
        return float(sorted_values[0])

    position = (
        (len(sorted_values) - 1)
        * percentile_value
        / 100
    )

    lower = int(position)
    upper = lower + 1

    if upper >= len(sorted_values):
        return float(sorted_values[lower])

    fraction = position - lower

    return (
        sorted_values[lower]
        + (
            sorted_values[upper]
            - sorted_values[lower]
        )
        * fraction
    )


# ---------------------------------------------------------
# Select lookup IDs
# ---------------------------------------------------------

def get_lookup_nodes():
    """
    Select deterministic Person IDs directly from the benchmark
    dataset rather than scanning all database nodes.

    This keeps benchmark setup independent of database scan
    performance and avoids unnecessary load on small instances.
    """

    data_file = PROJECT_ROOT / "data" / "edges.csv"

    if not data_file.exists():
        raise FileNotFoundError(
            f"Dataset not found: {data_file}"
        )

    ids = set()

    print(
        f"Reading lookup IDs from: {data_file}"
    )

    import csv

    with open(
        data_file,
        "r",
        encoding="utf-8",
        newline=""
    ) as file:

        reader = csv.DictReader(file)

        for row in reader:

            ids.add(
                int(row["source"])
            )

            ids.add(
                int(row["target"])
            )

    ids = sorted(ids)

    if len(ids) < LOOKUP_NODE_COUNT:
        raise RuntimeError(
            f"Only {len(ids)} node IDs found; "
            f"{LOOKUP_NODE_COUNT} are required."
        )

    rng = random.Random(
        RANDOM_SEED
    )

    selected = rng.sample(
        ids,
        LOOKUP_NODE_COUNT
    )

    return selected


# ---------------------------------------------------------
# Execute point lookup
# ---------------------------------------------------------

def execute_point_lookup(
    session,
    lookup_id
):
    """
    Execute one indexed point lookup.
    """

    result = session.run(
        POINT_LOOKUP_QUERY,
        lookup_id=lookup_id
    )

    record = result.single()

    if record is None:
        raise RuntimeError(
            f"Point lookup returned no result "
            f"for ID {lookup_id}"
        )

    return record["id"]


# ---------------------------------------------------------
# Execute filtered lookup
# ---------------------------------------------------------

def execute_filtered_lookup(
    session,
    bucket
):
    """
    Execute one non-indexed filtered lookup.
    """

    result = session.run(
        FILTERED_LOOKUP_QUERY,
        bucket=bucket
    )

    record = result.single()

    if record is None:
        raise RuntimeError(
            "Filtered lookup returned no result."
        )

    return record["result"]


# ---------------------------------------------------------
# Execute label/filter lookup
# ---------------------------------------------------------

def execute_label_filter(
    session,
    lower_bound,
    upper_bound
):
    """
    Execute one range/filter lookup.
    """

    result = session.run(
        LABEL_FILTER_QUERY,
        lower_bound=lower_bound,
        upper_bound=upper_bound
    )

    record = result.single()

    if record is None:
        raise RuntimeError(
            "Label/filter lookup returned no result."
        )

    return record["result"]


# ---------------------------------------------------------
# Benchmark point lookup
# ---------------------------------------------------------

def benchmark_point_lookup(
    session,
    lookup_ids
):
    """
    Benchmark indexed point lookups.
    """

    print()
    print("-" * 60)
    print("Benchmarking indexed point lookup")
    print("-" * 60)

    print(
        f"Warm-up: {WARMUP_ITERATIONS} iterations..."
    )

    for i in range(WARMUP_ITERATIONS):

        lookup_id = lookup_ids[
            i % len(lookup_ids)
        ]

        execute_point_lookup(
            session,
            lookup_id
        )

    print("Warm-up complete.")

    latencies = []

    print(
        f"Measurement: "
        f"{MEASURED_ITERATIONS} iterations..."
    )

    for i in range(MEASURED_ITERATIONS):

        lookup_id = lookup_ids[
            i % len(lookup_ids)
        ]

        start = time.perf_counter()

        execute_point_lookup(
            session,
            lookup_id
        )

        elapsed = (
            time.perf_counter() - start
        )

        latencies.append(
            elapsed * 1000
        )

    return build_latency_result(
        "indexed_point_lookup",
        latencies
    )


# ---------------------------------------------------------
# Benchmark filtered lookup
# ---------------------------------------------------------

def benchmark_filtered_lookup(
    session,
    lookup_ids
):
    """
    Benchmark a non-indexed filtered lookup.
    """

    print()
    print("-" * 60)
    print("Benchmarking non-indexed filtered lookup")
    print("-" * 60)

    print(
        f"Warm-up: {WARMUP_ITERATIONS} iterations..."
    )

    for i in range(WARMUP_ITERATIONS):

        lookup_id = lookup_ids[
            i % len(lookup_ids)
        ]

        bucket = lookup_id % 100

        execute_filtered_lookup(
            session,
            bucket
        )

    print("Warm-up complete.")

    latencies = []
    result_counts = []

    print(
        f"Measurement: "
        f"{MEASURED_ITERATIONS} iterations..."
    )

    for i in range(MEASURED_ITERATIONS):

        lookup_id = lookup_ids[
            i % len(lookup_ids)
        ]

        bucket = lookup_id % 100

        start = time.perf_counter()

        result_count = execute_filtered_lookup(
            session,
            bucket
        )

        elapsed = (
            time.perf_counter() - start
        )

        latencies.append(
            elapsed * 1000
        )

        result_counts.append(
            int(result_count)
        )

    result = build_latency_result(
        "non_indexed_filtered_lookup",
        latencies
    )

    result["result_count"] = {
        "min": min(result_counts),
        "max": max(result_counts),
        "mean": round(
            statistics.mean(result_counts),
            2
        )
    }

    return result


# ---------------------------------------------------------
# Benchmark label/range filter
# ---------------------------------------------------------

def benchmark_label_filter(
    session,
    lookup_ids
):
    """
    Benchmark a range filter over the Person label.

    The range is deliberately broad enough to return a
    meaningful number of nodes.
    """

    print()
    print("-" * 60)
    print("Benchmarking label/range filtered lookup")
    print("-" * 60)

    # Use deterministic ranges based on selected IDs.
    ranges = []

    for lookup_id in lookup_ids:

        lower_bound = max(
            0,
            lookup_id - 500
        )

        upper_bound = lookup_id + 500

        ranges.append(
            (
                lower_bound,
                upper_bound
            )
        )

    print(
        f"Warm-up: {WARMUP_ITERATIONS} iterations..."
    )

    for i in range(WARMUP_ITERATIONS):

        lower_bound, upper_bound = ranges[
            i % len(ranges)
        ]

        execute_label_filter(
            session,
            lower_bound,
            upper_bound
        )

    print("Warm-up complete.")

    latencies = []
    result_counts = []

    print(
        f"Measurement: "
        f"{MEASURED_ITERATIONS} iterations..."
    )

    for i in range(MEASURED_ITERATIONS):

        lower_bound, upper_bound = ranges[
            i % len(ranges)
        ]

        start = time.perf_counter()

        result_count = execute_label_filter(
            session,
            lower_bound,
            upper_bound
        )

        elapsed = (
            time.perf_counter() - start
        )

        latencies.append(
            elapsed * 1000
        )

        result_counts.append(
            int(result_count)
        )

    result = build_latency_result(
        "label_range_filtered_lookup",
        latencies
    )

    result["result_count"] = {
        "min": min(result_counts),
        "max": max(result_counts),
        "mean": round(
            statistics.mean(result_counts),
            2
        )
    }

    return result


# ---------------------------------------------------------
# Build latency statistics
# ---------------------------------------------------------

def build_latency_result(
    workload_name,
    latencies
):
    """
    Build standardized latency statistics.
    """

    result = {
        "workload": workload_name,

        "warmup_iterations": WARMUP_ITERATIONS,

        "measured_iterations": MEASURED_ITERATIONS,

        "latency_ms": {
            "p50": round(
                percentile(
                    latencies,
                    50
                ),
                4
            ),

            "p95": round(
                percentile(
                    latencies,
                    95
                ),
                4
            ),

            "mean": round(
                statistics.mean(latencies),
                4
            ),

            "min": round(
                min(latencies),
                4
            ),

            "max": round(
                max(latencies),
                4
            )
        }
    }

    latency = result["latency_ms"]

    print(
        f"p50:  {latency['p50']:.4f} ms"
    )

    print(
        f"p95:  {latency['p95']:.4f} ms"
    )

    print(
        f"mean: {latency['mean']:.4f} ms"
    )

    print(
        f"min:  {latency['min']:.4f} ms"
    )

    print(
        f"max:  {latency['max']:.4f} ms"
    )

    return result


# ---------------------------------------------------------
# Main benchmark
# ---------------------------------------------------------

def main():

    print("=" * 60)
    print("CognoDB Lookup Benchmark")
    print("=" * 60)

    print()
    print("Configuration:")
    print(
        f"  Random seed:        {RANDOM_SEED}"
    )
    print(
        f"  Lookup nodes:       {LOOKUP_NODE_COUNT}"
    )
    print(
        f"  Warm-up iterations: {WARMUP_ITERATIONS}"
    )
    print(
        f"  Measured iterations:{MEASURED_ITERATIONS}"
    )

    # -----------------------------------------------------
    # Connect
    # -----------------------------------------------------

    driver = GraphDatabase.driver(
        URI,
        auth=(USERNAME, PASSWORD)
    )

    try:

        print()
        print("Checking connectivity...")

        driver.verify_connectivity()

        print(
            "Connected to CognoDB successfully."
        )

        # -------------------------------------------------
        # Get deterministic IDs
        # -------------------------------------------------

        print()
        print("Selecting benchmark lookup nodes...")

        lookup_ids = get_lookup_nodes()

        print(
            f"Selected {len(lookup_ids)} lookup IDs."
        )

        print(
            f"Random seed: {RANDOM_SEED}"
        )

        # -------------------------------------------------
        # Run benchmarks
        # -------------------------------------------------

        with driver.session() as session:

            point_result = benchmark_point_lookup(
                session,
                lookup_ids
            )

            filtered_result = benchmark_filtered_lookup(
                session,
                lookup_ids
            )

            range_result = benchmark_label_filter(
                session,
                lookup_ids
            )

        # -------------------------------------------------
        # Build result document
        # -------------------------------------------------

        results = {

            "database": "CognoDB",

            "benchmark": "lookups",

            "configuration": {
                "random_seed": RANDOM_SEED,
                "lookup_node_count": len(lookup_ids),
                "warmup_iterations": WARMUP_ITERATIONS,
                "measured_iterations": MEASURED_ITERATIONS
            },

            "indexing": {
                "indexed_property": "Person.id",
                "index_type": (
                    "Uniqueness constraint / backing index"
                )
            },

            "methodology": {

                "indexed_point_lookup": (
                    "MATCH Person by exact indexed id"
                ),

                "non_indexed_filtered_lookup": (
                    "Filter Person nodes using "
                    "id modulo expression"
                ),

                "label_range_filtered_lookup": (
                    "Filter Person nodes using "
                    "an id range"
                ),

                "latency_unit": "milliseconds",

                "measurement": (
                    "Client-observed wall-clock latency "
                    "using time.perf_counter()"
                ),

                "result_transfer": (
                    "Aggregate counts are returned for "
                    "filtered workloads to minimize "
                    "network transfer"
                )
            },

            "lookup_ids": lookup_ids,

            "workloads": [
                point_result,
                filtered_result,
                range_result
            ]
        }

        # -------------------------------------------------
        # Save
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
        # Final summary
        # -------------------------------------------------

        print()
        print("=" * 60)
        print("LOOKUP BENCHMARK RESULTS")
        print("=" * 60)

        for workload in results["workloads"]:

            latency = workload["latency_ms"]

            print(
                f"{workload['workload']}: "
                f"p50={latency['p50']:.4f} ms, "
                f"p95={latency['p95']:.4f} ms"
            )

        print()
        print(
            f"Results saved to: {RESULT_FILE}"
        )

    finally:

        driver.close()


# ---------------------------------------------------------
# Entry point
# ---------------------------------------------------------

if __name__ == "__main__":
    main()