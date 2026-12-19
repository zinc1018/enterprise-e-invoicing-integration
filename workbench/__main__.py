"""Start the read-only workbench against an existing control store."""
import argparse
from pathlib import Path
from .server import serve


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("data/control-v2.sqlite"))
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8090)
    args = parser.parse_args(argv)
    if not args.db.is_file():
        parser.error("Control store missing. Run python -m middleware seed first.")
    serve(args.db, args.bind, args.port)


if __name__ == "__main__":
    main()
