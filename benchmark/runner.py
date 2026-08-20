import argparse
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BENCHMARK_DIR = PROJECT_ROOT / "benchmark"

WORKLOAD_SCRIPTS = {
    "memgraph": [
        "memgraph_loader.py",
        "memgraph_lookup_benchmark.py",
        "memgraph_read_benchmark.py",
        "memgraph_aggregation_benchmark.py",
        "memgraph_mixed_workload.py",
    ],
    "neo4j": [
        "neo4j_loader.py",
        "neo4j_lookup_benchmark.py",
        "neo4j_read_benchmark.py",
        "neo4j_aggregation_benchmark.py",
        "neo4j_mixed_workload.py",
    ],
    "arangodb": [
        "arangodb_loader.py",
        "arangodb_lookup_benchmark.py",
        "arangodb_read_benchmark.py",
        "arangodb_aggregation_benchmark.py",
        "arangodb_mixed_workload.py",
    ],
    "falkordb": [
        "falkordb_loader.py",
        "falkordb_lookup_benchmark.py",
        "falkordb_read_benchmark.py",
        "falkordb_aggregation_benchmark.py",
        "falkordb_mixed_workload.py",
    ],
    "kuzu": [
        "kuzu_loader.py",
        "kuzu_lookup_benchmark.py",
        "kuzu_read_benchmark.py",
        "kuzu_aggregation_benchmark.py",
        "kuzu_mixed_workload.py",
    ],
    "cognodb": [
        "loader.py",
        "lookup_benchmark.py",
        "read_benchmark.py",
        "aggregation_benchmark.py",
        "mixed_workload.py",
    ],
}


def run_script(script_name: str) -> bool:
    script_path = BENCHMARK_DIR / script_name
    if not script_path.exists():
        print(f"[ERROR] Script not found: {script_path}")
        return False

    print("\n" + "#" * 70)
    print(f"# RUNNING: {script_name}")
    print("#" * 70 + "\n")

    result = subprocess.run(
        [sys.executable, str(script_path)],
        cwd=str(PROJECT_ROOT)
    )

    if result.returncode != 0:
        print(f"\n[FAILED] {script_name} exited with code {result.returncode}")
        return False

    print(f"\n[SUCCESS] {script_name} completed successfully.")
    return True


def run_database_suite(db: str) -> bool:
    db = db.lower()
    if db not in WORKLOAD_SCRIPTS:
        print(f"[ERROR] Unknown database target: {db}. Available: {list(WORKLOAD_SCRIPTS.keys())}")
        return False

    print(f"\n=======================================================")
    print(f" Starting Benchmark Suite for {db.upper()}")
    print(f"=======================================================")

    for script in WORKLOAD_SCRIPTS[db]:
        success = run_script(script)
        if not success:
            print(f"\n[ABORTED] Suite aborted due to failure in {script}")
            return False

    print("\n" + "=" * 70)
    print(f" ALL BENCHMARKS COMPLETED FOR {db.upper()}")
    print("=" * 70)

    # Run comparisons and report update
    run_script("compare_results.py")
    run_script("generate_report.py")
    return True


def main():
    parser = argparse.ArgumentParser(description="Run graph database benchmarks.")
    parser.add_argument(
        "database",
        nargs="?",
        default="memgraph",
        help="Database to benchmark (e.g. memgraph, neo4j, cognodb)"
    )
    args = parser.parse_args()
    success = run_database_suite(args.database)
    if not success:
        sys.exit(1)


if __name__ == "__main__":
    main()
