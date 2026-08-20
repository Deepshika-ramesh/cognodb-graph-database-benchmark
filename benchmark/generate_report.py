import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = PROJECT_ROOT / "results"
REPORT_FILE = RESULTS_DIR / "benchmark_report.md"


def load(name):
    with open(RESULTS_DIR / name, "r", encoding="utf-8") as f:
        return json.load(f)


def ratio(a, b):
    return a / b if b else 0


def main():
    comparison = load("comparison.json")

    lines = []

    lines.append("# CognoDB vs Neo4j Benchmark Report\n")
    lines.append("## Dataset\n")
    lines.append("- Nodes: **91,489**")
    lines.append("- Relationships: **200,000**")
    lines.append("- Random seed: **42**")
    lines.append("- Warm-up iterations: **20**")
    lines.append("- Measured iterations: **100**\n")

    # ---------------------------------------------------------
    # INGESTION
    # ---------------------------------------------------------

    lines.append("## 1. Ingestion Performance\n")

    lines.append(
        "| Metric | CognoDB (s) | Neo4j (s) | CognoDB / Neo4j |"
    )
    lines.append("|---|---:|---:|---:|")

    for name, value in comparison["ingestion"].items():
        lines.append(
            f"| {name} | "
            f"{value['cognodb_seconds']:.4f} | "
            f"{value['neo4j_seconds']:.4f} | "
            f"{value['cognodb_vs_neo4j_ratio']:.2f}x |"
        )

    # ---------------------------------------------------------
    # LOOKUPS
    # ---------------------------------------------------------

    lines.append("\n## 2. Lookup Performance\n")

    lines.append("| Workload | CognoDB p50 (ms) | Neo4j p50 (ms) | Ratio |")
    lines.append("|---|---:|---:|---:|")

    for name, value in comparison["lookups"].items():
        cog = value["cognodb"]
        neo = value["neo4j"]

        if cog and neo:
            lines.append(
                f"| {name} | "
                f"{cog['p50']:.4f} | "
                f"{neo['p50']:.4f} | "
                f"{value['p50_ratio_cognodb_vs_neo4j']:.2f}x |"
            )

    # ---------------------------------------------------------
    # READ / TRAVERSAL
    # ---------------------------------------------------------

    lines.append("\n## 3. Read / Traversal Performance\n")

    lines.append("| Traversal | CognoDB p50 (ms) | Neo4j p50 (ms) | Ratio |")
    lines.append("|---|---:|---:|---:|")

    for name, value in comparison["read_traversal"].items():
        cog = value["cognodb"]
        neo = value["neo4j"]

        if cog and neo:
            lines.append(
                f"| {name} | "
                f"{cog['p50']:.4f} | "
                f"{neo['p50']:.4f} | "
                f"{value['p50_ratio_cognodb_vs_neo4j']:.2f}x |"
            )

    # ---------------------------------------------------------
    # AGGREGATION
    # ---------------------------------------------------------

    lines.append("\n## 4. Aggregation Performance\n")

    lines.append("| Workload | CognoDB p50 (ms) | Neo4j p50 (ms) | Ratio |")
    lines.append("|---|---:|---:|---:|")

    for name, value in comparison["aggregation"].items():
        cog = value["cognodb"]
        neo = value["neo4j"]

        if cog and neo:
            lines.append(
                f"| {name} | "
                f"{cog['p50']:.4f} | "
                f"{neo['p50']:.4f} | "
                f"{value['p50_ratio_cognodb_vs_neo4j']:.2f}x |"
            )

    # ---------------------------------------------------------
    # MIXED WORKLOAD
    # ---------------------------------------------------------

    lines.append("\n## 5. Mixed Read / Write Performance\n")

    lines.append(
        "| Clients | CognoDB ops/s | Neo4j ops/s | CognoDB / Neo4j |"
    )
    lines.append("|---:|---:|---:|---:|")

    for clients, value in comparison["mixed_workload"].items():

        cog = value["cognodb_throughput"]
        neo = value["neo4j_throughput"]

        ratio_value = (
            cog / neo
            if cog is not None and neo is not None and neo > 0
            else None
        )

        lines.append(
            f"| {clients} | "
            f"{cog:.4f} | "
            f"{neo:.4f} | "
            f"{ratio_value:.2f}x |"
        )

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------

    lines.append("\n## 6. Summary\n")

    lines.append(
        "The benchmark evaluates CognoDB and Neo4j using the same "
        "dataset, deterministic workload selection, warm-up iterations, "
        "and measured iterations."
    )

    lines.append(
        "\nThe results show that Neo4j currently provides substantially "
        "lower client-observed latency across point lookups, filtered "
        "queries, graph traversals, and aggregation workloads."
    )

    lines.append(
        "\nCognoDB ingestion performance is relatively close to Neo4j, "
        "while Neo4j demonstrates higher throughput under the tested "
        "mixed read/write workloads."
    )

    lines.append(
        "\nThese results should be interpreted as a benchmark of the "
        "current implementations and configurations rather than a "
        "general statement about the capabilities of either database."
    )

    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print("=" * 60)
    print("BENCHMARK REPORT GENERATED")
    print("=" * 60)
    print(f"Report: {REPORT_FILE}")


if __name__ == "__main__":
    main()