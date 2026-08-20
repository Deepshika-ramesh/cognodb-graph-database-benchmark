import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = PROJECT_ROOT / "results"
OUTPUT_FILE = RESULTS_DIR / "comparison.json"


FILES = {
    "cognodb_ingestion": RESULTS_DIR / "cognodb_ingestion.json",
    "neo4j_ingestion": RESULTS_DIR / "neo4j_ingestion.json",

    "cognodb_lookup": RESULTS_DIR / "cognodb_lookup_benchmark.json",
    "neo4j_lookup": RESULTS_DIR / "neo4j_lookup_benchmark.json",

    "cognodb_read": RESULTS_DIR / "cognodb_read_benchmark.json",
    "neo4j_read": RESULTS_DIR / "neo4j_read_benchmark.json",

    "cognodb_aggregation": RESULTS_DIR / "cognodb_aggregation_benchmark.json",
    "neo4j_aggregation": RESULTS_DIR / "neo4j_aggregation_benchmark.json",

    "cognodb_mixed": RESULTS_DIR / "cognodb_mixed_workload.json",
    "neo4j_mixed": RESULTS_DIR / "neo4j_mixed_workload.json",
}


# ============================================================
# Helpers
# ============================================================

def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_workload(data, name):
    """
    Supports both:
      - Neo4j format: benchmarks -> {name: {...}}
      - CognoDB format: workloads -> [{workload: name, ...}]
    """

    # Neo4j format
    if isinstance(data.get("benchmarks"), dict):
        benchmark = data["benchmarks"].get(name)

        if benchmark is not None:
            return {
                "p50": benchmark.get("p50_ms"),
                "p95": benchmark.get("p95_ms"),
                "mean": benchmark.get("mean_ms"),
                "min": benchmark.get("min_ms"),
                "max": benchmark.get("max_ms"),
            }

    # CognoDB format
    if isinstance(data.get("workloads"), list):
        for workload in data["workloads"]:

            if workload.get("workload") != name:
                continue

            latency = workload.get("latency_ms", {})

            return {
                "p50": latency.get("p50"),
                "p95": latency.get("p95"),
                "mean": latency.get("mean"),
                "min": latency.get("min"),
                "max": latency.get("max"),
            }

    return None


def print_latency(name, cog, neo):

    print(f"\n{name}")

    if cog is None:
        print("  CognoDB: missing")
        return

    if neo is None:
        print("  Neo4j: missing")
        return

    print(
        f"  p50: CognoDB={cog['p50']:.4f} ms | "
        f"Neo4j={neo['p50']:.4f} ms"
    )

    print(
        f"  p95: CognoDB={cog['p95']:.4f} ms | "
        f"Neo4j={neo['p95']:.4f} ms"
    )


def calculate_latency_ratio(cognodb, neo4j):

    if not cognodb or not neo4j:
        return None

    if cognodb.get("p50") is None or neo4j.get("p50") is None:
        return None

    if neo4j["p50"] == 0:
        return None

    return cognodb["p50"] / neo4j["p50"]


def get_mixed_results(data):

    results = {}

    # CognoDB / Neo4j format
    if isinstance(data.get("results"), list):

        for item in data["results"]:

            concurrency = item.get("concurrency")

            if concurrency is not None:
                results[str(concurrency)] = item

        return results

    # Fallback format
    if isinstance(data.get("benchmarks"), dict):

        for key, value in data["benchmarks"].items():
            results[str(key)] = value

        return results

    return results


def get_throughput(item):

    if item is None:
        return None

    # CognoDB format
    throughput = item.get("throughput")

    if isinstance(throughput, dict):
        value = throughput.get("successful_operations_per_second")
        if isinstance(value, (int, float)):
            return value

    if isinstance(throughput, (int, float)):
        return throughput

    # Neo4j format
    value = item.get("throughput_ops_per_second")

    if isinstance(value, (int, float)):
        return value

    return None


# ============================================================
# Main
# ============================================================

def main():

    print("=" * 60)
    print("CognoDB vs Neo4j Benchmark Comparison")
    print("=" * 60)

    print("\nLoading benchmark results...")

    data = {}

    for name, path in FILES.items():

        if not path.exists():
            raise FileNotFoundError(
                f"Missing result file: {path}"
            )

        data[name] = load_json(path)

    print("All result files loaded successfully.")

    # ========================================================
    # INGESTION
    # ========================================================

    print("\n" + "-" * 60)
    print("INGESTION")
    print("-" * 60)

    cog_ing = data["cognodb_ingestion"]["timing_seconds"]
    neo_ing = data["neo4j_ingestion"]["timing_seconds"]

    ingestion = {}

    for metric in [
        "node_load",
        "relationship_load",
        "total_ingestion",
    ]:

        cog_value = cog_ing[metric]
        neo_value = neo_ing[metric]

        ratio = (
            cog_value / neo_value
            if neo_value
            else None
        )

        ingestion[metric] = {
            "cognodb_seconds": cog_value,
            "neo4j_seconds": neo_value,
            "cognodb_vs_neo4j_ratio": ratio,
        }

        print(
            f"{metric}: "
            f"CognoDB={cog_value:.4f}s | "
            f"Neo4j={neo_value:.4f}s"
        )

    # ========================================================
    # LOOKUPS
    # ========================================================

    print("\n" + "-" * 60)
    print("LOOKUPS")
    print("-" * 60)

    lookup_names = [
        "indexed_point_lookup",
        "non_indexed_filtered_lookup",
        "label_range_filtered_lookup",
    ]

    lookups = {}

    for name in lookup_names:

        cog = get_workload(
            data["cognodb_lookup"],
            name
        )

        neo = get_workload(
            data["neo4j_lookup"],
            name
        )

        print_latency(name, cog, neo)

        lookups[name] = {
            "cognodb": cog,
            "neo4j": neo,
            "p50_ratio_cognodb_vs_neo4j":
                calculate_latency_ratio(cog, neo),
        }

    # ========================================================
    # READ / TRAVERSAL
    # ========================================================

    print("\n" + "-" * 60)
    print("READ / TRAVERSAL")
    print("-" * 60)

    read_names = [
        "1-hop",
        "2-hop",
        "3-hop",
    ]

    read_traversal = {}

    for name in read_names:

        cog = get_workload(
            data["cognodb_read"],
            name
        )

        neo = get_workload(
            data["neo4j_read"],
            name
        )

        print_latency(name, cog, neo)

        read_traversal[name] = {
            "cognodb": cog,
            "neo4j": neo,
            "p50_ratio_cognodb_vs_neo4j":
                calculate_latency_ratio(cog, neo),
        }

    # ========================================================
    # AGGREGATION
    # ========================================================

    print("\n" + "-" * 60)
    print("AGGREGATION")
    print("-" * 60)

    aggregation_names = [
        "node_count",
        "relationship_type_group_by",
    ]

    aggregation = {}

    for name in aggregation_names:

        cog = get_workload(
            data["cognodb_aggregation"],
            name
        )

        neo = get_workload(
            data["neo4j_aggregation"],
            name
        )

        print_latency(name, cog, neo)

        aggregation[name] = {
            "cognodb": cog,
            "neo4j": neo,
            "p50_ratio_cognodb_vs_neo4j":
                calculate_latency_ratio(cog, neo),
        }

    # ========================================================
    # MIXED WORKLOAD
    # ========================================================

    print("\n" + "-" * 60)
    print("MIXED READ / WRITE")
    print("-" * 60)

    cog_mixed = get_mixed_results(
        data["cognodb_mixed"]
    )

    neo_mixed = get_mixed_results(
        data["neo4j_mixed"]
    )

    mixed_workload = {}

    concurrency_levels = sorted(
        set(cog_mixed.keys()) |
        set(neo_mixed.keys()),
        key=lambda x: int(x)
    )

    for level in concurrency_levels:

        cog_item = cog_mixed.get(level)
        neo_item = neo_mixed.get(level)

        cog_throughput = get_throughput(cog_item)
        neo_throughput = get_throughput(neo_item)

        print(f"\n{level} clients")

        print(
            "  CognoDB throughput: "
            + (
                f"{cog_throughput:.4f} ops/sec"
                if cog_throughput is not None
                else "unavailable"
            )
        )

        print(
            "  Neo4j throughput:   "
            + (
                f"{neo_throughput:.4f} ops/sec"
                if neo_throughput is not None
                else "unavailable"
            )
        )

        throughput_ratio = None

        if (
            cog_throughput is not None
            and neo_throughput is not None
            and neo_throughput > 0
        ):
            throughput_ratio = (
                cog_throughput / neo_throughput
            )

        mixed_workload[level] = {
            "cognodb": cog_item,
            "neo4j": neo_item,
            "cognodb_throughput":
                cog_throughput,
            "neo4j_throughput":
                neo_throughput,
            "throughput_ratio_cognodb_vs_neo4j":
                throughput_ratio,
        }

    # ========================================================
    # SUMMARY
    # ========================================================

    summary = {
        "dataset": {
            "nodes": 91489,
            "relationships": 200000,
        },

        "ingestion": ingestion,

        "lookups": lookups,

        "read_traversal": read_traversal,

        "aggregation": aggregation,

        "mixed_workload": mixed_workload,
    }

    # ========================================================
    # Save
    # ========================================================

    with open(
        OUTPUT_FILE,
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            summary,
            f,
            indent=2
        )

    print("\n" + "=" * 60)
    print("COMPARISON COMPLETE")
    print("=" * 60)

    print(
        f"Comparison saved to:\n{OUTPUT_FILE}"
    )


if __name__ == "__main__":
    main()