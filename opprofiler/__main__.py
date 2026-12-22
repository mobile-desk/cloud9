"""Build web/data.json from series files, or from made-up sample data."""

import argparse
import json
import tempfile
from pathlib import Path

from .grid import BUCKETS, parse_series
from .maps import describe
from .synth import write_series

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "web" / "data.json"
SITE_NAMES = ROOT / "site_names.json"


def build(paths, output, synthetic=False):
    maps = {}
    records = [record for path in paths for record in parse_series(path, maps)]
    names = json.loads(SITE_NAMES.read_text(encoding="utf-8")) if SITE_NAMES.exists() else {}
    output.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "synthetic": synthetic,
        "buckets": [b[0] for b in BUCKETS],
        "rounds": records,
        "maps": {name: describe(stats, names.get(name, {})) for name, stats in maps.items()},
    }
    output.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    return len(records)


def main():
    parser = argparse.ArgumentParser(prog="opprofiler", description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--sample", action="store_true", help="use made-up data")
    source.add_argument("--input", type=Path, help="folder of events_*_grid.jsonl[.zst] files")
    parser.add_argument("--limit", type=int, help="read at most this many series")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()

    if args.sample:
        with tempfile.TemporaryDirectory() as folder:
            paths = [
                write_series(Path(folder) / f"events_{i}_grid.jsonl", f"sample-{i}", name, seed=i)
                for i, name in enumerate(("sample-map-north", "sample-map-south"), 1)
            ]
            count = build(paths, args.output, synthetic=True)
    else:
        paths = sorted(args.input.glob("events_*_grid.jsonl*"))[: args.limit]
        if not paths:
            parser.error(f"no series files found in {args.input}")
        count = build(paths, args.output)
    print(f"{count} team-rounds from {len(paths)} series written to {args.output}")


if __name__ == "__main__":
    main()
