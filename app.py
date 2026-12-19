"""Compatibility launcher for the original app.py commands."""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
from middleware.__main__ import DEFAULT, main as worker
from middleware.persistence import connect
from workbench.__main__ import main as review


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT)
    parser.add_argument("command", choices=["serve", "import", "dispatch"])
    parser.add_argument("options", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    base = ["--db", str(args.db)]
    if args.command != "serve":
        return worker(base + [args.command] + args.options)
    if "--seed" in args.options:
        args.options.remove("--seed")
        worker(base + ["seed"])
    elif not args.db.exists():
        args.db.parent.mkdir(exist_ok=True, parents=True)
        with closing(connect(args.db)):
            pass
    return review(base + args.options)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, sqlite3.Error) as exc:
        sys.exit(str(exc))
