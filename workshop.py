"""VS Code launcher. Run this file with the system Python 3.12."""

import argparse
import os
import subprocess
import sys
import venv
from pathlib import Path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["prepare", "start", "demo", "status", "stop", "test"])
    args = p.parse_args()
    if sys.version_info < (3, 12):  # noqa: UP036
        p.error("Python 3.12+ required")
    root = Path(__file__).resolve().parent
    env = root / ".venv"
    py = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not py.exists():
        venv.create(env, with_pip=True)

    def run(*args):
        subprocess.run([py, *args], cwd=root, check=True)

    marker = env / "portable-pg-ready"
    if args.action == "prepare" or not marker.exists():
        run("-m", "pip", "install", "-e", ".[bundled]")
        marker.touch()
    if args.action == "test":
        run("-m", "pip", "install", "-e", ".[bundled,test]")
        run("-m", "pytest", "-q")
    elif args.action == "demo":
        run("-m", "examples.research")
    elif args.action != "prepare":
        run("-m", "portable_pg", args.action)


if __name__ == "__main__":
    main()
