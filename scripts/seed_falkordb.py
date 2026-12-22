"""Replaces the graph with a dataset file, by default the bundled Trishuli network.

Usage: python -m scripts.seed_falkordb [--file network.json]
"""

import argparse
import json
import logging
import sys
from pathlib import Path

from backend import config
from backend.errors import GraphUnavailableError, InvalidDatasetError
from backend.ingest import import_file


def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--file", "-f", type=Path, default=config.DATASET_FILE, help="dataset JSON file")
    args = parser.parse_args()
    try:
        counts = import_file(args.file)
    except (GraphUnavailableError, InvalidDatasetError, OSError, json.JSONDecodeError) as exc:
        print(f"Import failed, the graph is unchanged: {exc}", file=sys.stderr)
        return 1
    print(f"Loaded {args.file.name} into '{config.FALKORDB_GRAPH}': {counts}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
