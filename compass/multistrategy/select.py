"""Publish a research candidate batch for one strategy and one run."""

import argparse
from pathlib import Path
from .replay import select

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("strategy", choices=["chanlun", "stock2"])
    p.add_argument("run_id")
    args = p.parse_args()
    print(select(args.root, args.strategy, args.run_id))
