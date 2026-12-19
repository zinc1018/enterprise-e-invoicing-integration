"""Batch commands for the AP integration worker."""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
from .orchestration import dispatch, receive
from .persistence import connect

DEFAULT = Path("data/control-v3.sqlite")
SAMPLE = Path(__file__).resolve().parents[1] / "samples/intake.json"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("import", help="Stage and evaluate a manifest").add_argument("manifest", type=Path)
    commands.add_parser("dispatch", help="Deliver pending messages").add_argument("--lose-ack", action="store_true")
    commands.add_parser("seed", help="Initialize an empty demo database")
    args = parser.parse_args(argv)
    args.db.parent.mkdir(exist_ok=True, parents=True)
    with closing(connect(args.db)) as db:
        if args.action == "seed":
            if db.execute("SELECT 1 FROM receipt LIMIT 1").fetchone():
                print("Existing records preserved")
                return 0
            receive(db, SAMPLE)
        if args.action == "import":
            outcomes = receive(db, args.manifest)
            for ref, outcome in outcomes:
                print(ref, outcome)
            return 2 if any(o == "Source conflict" for _, o in outcomes) else 0
        dispatch(db, args.action == "dispatch" and args.lose_ack)
        print("Mock ERP inbox:", db.execute("SELECT count(*) FROM receiver").fetchone()[0])
        return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, sqlite3.Error) as exc:
        sys.exit(str(exc))
