import argparse
import json
import subprocess

import psycopg
from filelock import Timeout

from . import Manager, ManagerError


def main():
    parser = argparse.ArgumentParser(description="Private PostgreSQL 17 cluster")
    parser.add_argument("--home", default=".portable-pg")
    parser.add_argument("--port", type=int, default=0)
    commands = parser.add_subparsers(dest="action", required=True)
    for verb in ("start", "status", "stop", "create", "backup", "restore"):
        child = commands.add_parser(verb)
        if verb in ("create", "backup", "restore"):
            child.add_argument("database")
        if verb in ("backup", "restore"):
            child.add_argument("archive")
    args = parser.parse_args()
    try:
        m = Manager(args.home, port=args.port)
        match args.action:
            case "start":
                m.start()
            case "stop":
                m.stop()
            case "create":
                m.create(args.database)
            case "backup":
                m.backup(args.database, args.archive)
            case "restore":
                m.restore(args.archive, args.database)
        print(json.dumps(m.status(), indent=2))
    except (
        ManagerError,
        ValueError,
        Timeout,
        OSError,
        subprocess.CalledProcessError,
        psycopg.Error,
    ) as exc:
        parser.exit(1, f"portable-pg: {exc}\n")


if __name__ == "__main__":
    main()
