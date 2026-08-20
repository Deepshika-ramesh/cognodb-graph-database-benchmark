import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = PROJECT_ROOT / "results"
OUTPUT_FILE = RESULTS_DIR / "comparison.json"

KNOWN_DATABASES = ["cognodb", "neo4j", "memgraph", "falkordb", "tigergraph", "arangodb", "kuzu"]


def load_json(path):
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_workload(data, name):
    if not data:
        return None

    # Standard / Neo4j / Memgraph format: benchmarks -> {name: {...}}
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

    # CognoDB format: workloads -> [{workload: name, ...}]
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


def get_mixed_results(data):
    results = {}
    if not data:
        return results

    if isinstance(data.get("results"), list):
        for item in data["results"]:
            concurrency = item.get("concurrency")
            if concurrency is not None:
                results[str(concurrency)] = item
        return results

    if isinstance(data.get("benchmarks"), dict):
        for key, value in data["benchmarks"].items():
            results[str(key)] = value
        return results

    return results


def get_throughput(item):
    if item is None:
        return None
    throughput = item.get("throughput")
    if isinstance(throughput, dict):
        val = throughput.get("successful_operations_per_second")
        if isinstance(val, (int, float)):
            return val
    if isinstance(throughput, (int, float)):
        return throughput
    val = item.get("throughput_ops_per_second")
    if isinstance(val, (int, float)):
        return val
    return None


def main():
    print("=" * 60)
    print("Multi-Database Graph Benchmark Comparison")
    print("=" * 60)

    # Detect present databases
    active_dbs = []
    for db in KNOWN_DATABASES:
        # Check if at least ingestion or lookup exists
        ing_file = RESULTS_DIR / f"{db}_ingestion.json"
        if ing_file.exists():
            active_dbs.append(db)

    print(f"Detected databases with benchmark results: {active_dbs}\n")

    # Load all database files
    db_data = {}
    for db in active_dbs:
        db_data[db] = {
            "ingestion": load_json(RESULTS_DIR / f"{db}_ingestion.json"),
            "lookup": load_json(RESULTS_DIR / f"{db}_lookup_benchmark.json"),
            "read": load_json(RESULTS_DIR / f"{db}_read_benchmark.json"),
            "aggregation": load_json(RESULTS_DIR / f"{db}_aggregation_benchmark.json"),
            "mixed": load_json(RESULTS_DIR / f"{db}_mixed_workload.json"),
        }

    # ========================================================
    # 1. INGESTION
    # ========================================================
    print("-" * 60)
    print("INGESTION")
    print("-" * 60)

    ingestion = {}
    metrics = ["node_load", "relationship_load", "total_ingestion"]

    for metric in metrics:
        metric_data = {}
        for db in active_dbs:
            ing = db_data[db]["ingestion"]
            if ing and "timing_seconds" in ing and metric in ing["timing_seconds"]:
                metric_data[f"{db}_seconds"] = ing["timing_seconds"][metric]
            else:
                metric_data[f"{db}_seconds"] = None

        # CognoDB baseline comparisons
        cog_val = metric_data.get("cognodb_seconds")
        if cog_val is not None:
            for db in active_dbs:
                if db != "cognodb":
                    target_val = metric_data.get(f"{db}_seconds")
                    ratio = (cog_val / target_val) if target_val else None
                    metric_data[f"cognodb_vs_{db}_ratio"] = ratio

        ingestion[metric] = metric_data
        print(f"  {metric}: " + " | ".join(f"{db.capitalize()}={metric_data.get(f'{db}_seconds')}s" for db in active_dbs))

    # ========================================================
    # 2. LOOKUPS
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
        workload_data = {}
        for db in active_dbs:
            workload_data[db] = get_workload(db_data[db]["lookup"], name)

        cog = workload_data.get("cognodb")
        if cog and cog.get("p50") is not None:
            for db in active_dbs:
                if db != "cognodb":
                    target = workload_data.get(db)
                    ratio = (cog["p50"] / target["p50"]) if target and target.get("p50") else None
                    workload_data[f"p50_ratio_cognodb_vs_{db}"] = ratio

        lookups[name] = workload_data
        print(f"  {name}: " + " | ".join(
            f"{db.capitalize()} p50={workload_data[db]['p50']:.4f}ms"
            for db in active_dbs if workload_data.get(db) and workload_data[db].get("p50") is not None
        ))

    # ========================================================
    # 3. READ / TRAVERSAL
    # ========================================================
    print("\n" + "-" * 60)
    print("READ / TRAVERSAL")
    print("-" * 60)

    read_names = ["1-hop", "2-hop", "3-hop"]
    read_traversal = {}

    for name in read_names:
        workload_data = {}
        for db in active_dbs:
            workload_data[db] = get_workload(db_data[db]["read"], name)

        cog = workload_data.get("cognodb")
        if cog and cog.get("p50") is not None:
            for db in active_dbs:
                if db != "cognodb":
                    target = workload_data.get(db)
                    ratio = (cog["p50"] / target["p50"]) if target and target.get("p50") else None
                    workload_data[f"p50_ratio_cognodb_vs_{db}"] = ratio

        read_traversal[name] = workload_data
        print(f"  {name}: " + " | ".join(
            f"{db.capitalize()} p50={workload_data[db]['p50']:.4f}ms"
            for db in active_dbs if workload_data.get(db) and workload_data[db].get("p50") is not None
        ))

    # ========================================================
    # 4. AGGREGATION
    # ========================================================
    print("\n" + "-" * 60)
    print("AGGREGATION")
    print("-" * 60)

    aggregation_names = ["node_count", "relationship_type_group_by"]
    aggregation = {}

    for name in aggregation_names:
        workload_data = {}
        for db in active_dbs:
            workload_data[db] = get_workload(db_data[db]["aggregation"], name)

        cog = workload_data.get("cognodb")
        if cog and cog.get("p50") is not None:
            for db in active_dbs:
                if db != "cognodb":
                    target = workload_data.get(db)
                    ratio = (cog["p50"] / target["p50"]) if target and target.get("p50") else None
                    workload_data[f"p50_ratio_cognodb_vs_{db}"] = ratio

        aggregation[name] = workload_data
        print(f"  {name}: " + " | ".join(
            f"{db.capitalize()} p50={workload_data[db]['p50']:.4f}ms"
            for db in active_dbs if workload_data.get(db) and workload_data[db].get("p50") is not None
        ))

    # ========================================================
    # 5. MIXED WORKLOAD
    # ========================================================
    print("\n" + "-" * 60)
    print("MIXED READ / WRITE")
    print("-" * 60)

    db_mixed = {db: get_mixed_results(db_data[db]["mixed"]) for db in active_dbs}
    all_levels = set()
    for m in db_mixed.values():
        all_levels.update(m.keys())

    concurrency_levels = sorted(all_levels, key=lambda x: int(x))
    mixed_workload = {}

    for level in concurrency_levels:
        level_data = {}
        for db in active_dbs:
            item = db_mixed[db].get(level)
            tp = get_throughput(item)
            level_data[db] = item
            level_data[f"{db}_throughput"] = tp

        cog_tp = level_data.get("cognodb_throughput")
        if cog_tp is not None:
            for db in active_dbs:
                if db != "cognodb":
                    target_tp = level_data.get(f"{db}_throughput")
                    ratio = (cog_tp / target_tp) if target_tp and target_tp > 0 else None
                    level_data[f"throughput_ratio_cognodb_vs_{db}"] = ratio

        mixed_workload[level] = level_data
        print(f"  {level} clients: " + " | ".join(
            f"{db.capitalize()}={level_data.get(f'{db}_throughput'):.2f} ops/s"
            for db in active_dbs if level_data.get(f'{db}_throughput') is not None
        ))

    # ========================================================
    # SUMMARY
    # ========================================================
    summary = {
        "databases": active_dbs,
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

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print("\n" + "=" * 60)
    print(f"COMPARISON COMPLETE ({len(active_dbs)} databases aggregated)")
    print("=" * 60)
    print(f"Saved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()