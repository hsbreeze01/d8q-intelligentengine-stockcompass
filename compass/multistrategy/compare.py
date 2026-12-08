"""Run both research strategies on the same archive and retain paired selection IDs."""

import argparse
from pathlib import Path
from .replay import run, select


def compare(archive, root, day):
    baseline = run(archive, root, day, "chanlun")
    evidence = run(archive, root, day, "stock2")
    return select(root, baseline), select(root, baseline, evidence)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("root", type=Path)
    p.add_argument("days", nargs="+")
    args = p.parse_args()
    for day in args.days:
        print(day, *compare(args.archive, args.root, day))
