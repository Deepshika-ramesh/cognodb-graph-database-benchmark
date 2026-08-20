import csv
import gzip
import os
import random
import shutil
import tarfile
from pathlib import Path

import requests


DATA_DIR = Path("data")

SOURCE_URL = "https://snap.stanford.edu/data/soc-pokec-relationships.txt.gz"

RAW_FILE = DATA_DIR / "soc-pokec-relationships.txt.gz"
EDGE_FILE = DATA_DIR / "soc-pokec-relationships.txt"
OUTPUT_FILE = DATA_DIR / "edges.csv"

TARGET_RELATIONSHIPS = 200_000
RANDOM_SEED = 42


def download_dataset():
    DATA_DIR.mkdir(exist_ok=True)

    if RAW_FILE.exists():
        print("Dataset archive already exists.")
        return

    print("Downloading SNAP soc-Pokec dataset...")

    response = requests.get(SOURCE_URL, stream=True, timeout=60)
    response.raise_for_status()

    with open(RAW_FILE, "wb") as file:
        for chunk in response.iter_content(chunk_size=1024 * 1024):
            if chunk:
                file.write(chunk)

    print(f"Downloaded: {RAW_FILE}")


def extract_dataset():
    if EDGE_FILE.exists():
        print("Dataset already extracted.")
        return

    print("Extracting dataset...")

    with gzip.open(RAW_FILE, "rb") as source:
        with open(EDGE_FILE, "wb") as destination:
            shutil.copyfileobj(source, destination)

    print(f"Extracted: {EDGE_FILE}")


def create_subset():
    print("Creating deterministic benchmark subset...")

    edges = []

    with open(EDGE_FILE, "r", encoding="utf-8") as file:
        for line in file:
            line = line.strip()

            if not line or line.startswith("#"):
                continue

            parts = line.split()

            if len(parts) < 2:
                continue

            source = int(parts[0])
            target = int(parts[1])

            edges.append((source, target))

            if len(edges) >= TARGET_RELATIONSHIPS:
                break

    if len(edges) < TARGET_RELATIONSHIPS:
        raise RuntimeError(
            f"Only found {len(edges)} relationships, "
            f"but {TARGET_RELATIONSHIPS} are required."
        )

    # Make the subset deterministic.
    random.Random(RANDOM_SEED).shuffle(edges)

    edges = edges[:TARGET_RELATIONSHIPS]

    nodes = sorted(
        set(source for source, _ in edges)
        | set(target for _, target in edges)
    )

    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)

        writer.writerow(["source", "target"])

        writer.writerows(edges)

    print()
    print("Dataset created successfully!")
    print(f"Relationships: {len(edges):,}")
    print(f"Nodes:         {len(nodes):,}")
    print(f"Output:        {OUTPUT_FILE}")


def main():
    download_dataset()
    extract_dataset()
    create_subset()


if __name__ == "__main__":
    main()