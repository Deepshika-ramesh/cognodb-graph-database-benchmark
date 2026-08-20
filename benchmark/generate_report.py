import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = PROJECT_ROOT / "results"
REPORT_FILE = RESULTS_DIR / "benchmark_report.md"


def load(name):
    with open(RESULTS_DIR / name, "r", encoding="utf-8") as f:
        return json.load(f)


def main():
    comparison = load("comparison.json")
    dbs = comparison.get("databases", ["cognodb", "neo4j"])
    db_headers = [db.capitalize() for db in dbs]

    lines = []
    lines.append("# Cloud Graph Database Benchmark Report")
    lines.append(f"\n*Evaluated Platforms: {', '.join(db_headers)}*\n")

    lines.append("## Dataset & Methodology")
    lines.append("- **Nodes:** 91,489")
    lines.append("- **Relationships:** 200,000")
    lines.append("- **Deterministic Random Seed:** 42")
    lines.append("- **Warm-up Iterations:** 20")
    lines.append("- **Measured Iterations:** 100")
    lines.append("- **Mixed Workload Concurrency:** 1, 10, 40 concurrent workers (80% read / 20% write)\n")

    # 1. Ingestion
    lines.append("## 1. Ingestion Performance\n")
    header_row = "| Metric | " + " | ".join(f"{h} (s)" for h in db_headers) + " |"
    sep_row = "|:---| " + " | ".join("---:" for _ in db_headers) + " |"
    lines.append(header_row)
    lines.append(sep_row)

    for metric, data in comparison.get("ingestion", {}).items():
        row_vals = []
        for db in dbs:
            val = data.get(f"{db}_seconds")
            row_vals.append(f"{val:.4f}" if val is not None else "N/A")
        lines.append(f"| {metric} | " + " | ".join(row_vals) + " |")

    # 2. Lookups
    lines.append("\n## 2. Lookup Performance (p50 / p95 Latency in ms)\n")
    header_row = "| Workload | " + " | ".join(f"{h} p50 / p95" for h in db_headers) + " |"
    sep_row = "|:---| " + " | ".join("---:" for _ in db_headers) + " |"
    lines.append(header_row)
    lines.append(sep_row)

    for name, data in comparison.get("lookups", {}).items():
        row_vals = []
        for db in dbs:
            item = data.get(db)
            if item and item.get("p50") is not None and item.get("p95") is not None:
                row_vals.append(f"{item['p50']:.3f} / {item['p95']:.3f}")
            else:
                row_vals.append("N/A")
        lines.append(f"| {name} | " + " | ".join(row_vals) + " |")

    # 3. Read / Traversal
    lines.append("\n## 3. Read / Graph Traversal Latency (p50 / p95 in ms)\n")
    header_row = "| Traversal Depth | " + " | ".join(f"{h} p50 / p95" for h in db_headers) + " |"
    sep_row = "|:---| " + " | ".join("---:" for _ in db_headers) + " |"
    lines.append(header_row)
    lines.append(sep_row)

    for name, data in comparison.get("read_traversal", {}).items():
        row_vals = []
        for db in dbs:
            item = data.get(db)
            if item and item.get("p50") is not None and item.get("p95") is not None:
                row_vals.append(f"{item['p50']:.3f} / {item['p95']:.3f}")
            else:
                row_vals.append("N/A")
        lines.append(f"| {name} | " + " | ".join(row_vals) + " |")

    # 4. Aggregations
    lines.append("\n## 4. Aggregation Latency (p50 / p95 in ms)\n")
    header_row = "| Aggregation Query | " + " | ".join(f"{h} p50 / p95" for h in db_headers) + " |"
    sep_row = "|:---| " + " | ".join("---:" for _ in db_headers) + " |"
    lines.append(header_row)
    lines.append(sep_row)

    for name, data in comparison.get("aggregation", {}).items():
        row_vals = []
        for db in dbs:
            item = data.get(db)
            if item and item.get("p50") is not None and item.get("p95") is not None:
                row_vals.append(f"{item['p50']:.3f} / {item['p95']:.3f}")
            else:
                row_vals.append("N/A")
        lines.append(f"| {name} | " + " | ".join(row_vals) + " |")

    # 5. Mixed Workload
    lines.append("\n## 5. Concurrent Mixed Read/Write Throughput (ops/sec)\n")
    header_row = "| Concurrency (Clients) | " + " | ".join(f"{h} (ops/s)" for h in db_headers) + " |"
    sep_row = "|:---| " + " | ".join("---:" for _ in db_headers) + " |"
    lines.append(header_row)
    lines.append(sep_row)

    for clients, data in comparison.get("mixed_workload", {}).items():
        row_vals = []
        for db in dbs:
            val = data.get(f"{db}_throughput")
            row_vals.append(f"{val:.2f}" if val is not None else "N/A")
        lines.append(f"| {clients} clients | " + " | ".join(row_vals) + " |")

    # 6. Resource Caveats & Analysis
    lines.append("\n## 6. Resource Specifications & Comparability Notes\n")
    lines.append("- **CognoDB Cloud:** 0.5 vCPU, 256 MB RAM, 1 GB disk (Free tier).")
    lines.append("- **Neo4j:** Standard community instance (local / managed).")
    if "memgraph" in dbs:
        lines.append("- **Memgraph Cloud:** In-memory graph engine running on managed cloud instance (minimum tier ~1 GB RAM). Note: In-memory architecture provides ultra-low latency but requires distinct RAM allocation compared to disk-backed engines.")
    lines.append("\n*All workloads were executed using the same deterministic seed, identical client machine/network region conditions, and warm-up cycles.*")

    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print("=" * 60)
    print("BENCHMARK REPORT GENERATED")
    print("=" * 60)
    print(f"Report: {REPORT_FILE}")


if __name__ == "__main__":
    main()