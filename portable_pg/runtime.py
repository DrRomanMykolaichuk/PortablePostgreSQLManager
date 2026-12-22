"""Native cluster lifecycle. The caller owns the private directory and its configuration."""

import os
import re
import socket
import subprocess
from pathlib import Path


class ManagerError(RuntimeError):
    pass


def private_home(path: Path):
    if path.is_symlink():
        raise ManagerError("Refusing a symlink as a cluster home")
    created = not path.exists()
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name == "nt" and created:
        sid = re.search(
            rb"S-1-[0-9-]+", subprocess.check_output(["whoami.exe", "/user", "/fo", "csv", "/nh"])
        )
        if not sid:
            raise ManagerError("Cannot identify the Windows account")
        subprocess.run(
            [
                "icacls.exe",
                str(path),
                "/inheritance:r",
                "/grant:r",
                f"*{sid[0].decode()}:(OI)(CI)F",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
    if os.name != "nt" and (path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077):
        raise ManagerError("Choose a dedicated private directory owned by this user (0700)")


def free_port(port):
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError("Use a TCP port from 1 to 65535 or 0 for automatic selection")
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", port))
        except OSError as exc:
            raise ManagerError(f"Cannot bind local port {port}. Check for another server.") from exc
        return sock.getsockname()[1]


class Runtime:
    """Use only for a trusted local PostgreSQL 17 data directory."""

    def __init__(self, home, bin_dir=None):
        self.home = Path(home).absolute()
        self.data = self.home / "data"
        folder = bin_dir or os.getenv("PORTABLE_PG_BIN")
        if not folder:
            try:
                from postgresql_binaries import bin as pg_bin
            except ImportError as exc:
                raise ManagerError("Install the bundled extra or set PORTABLE_PG_BIN") from exc
            folder = pg_bin()
        self.bin = Path(folder).resolve()
        if self.data.is_symlink():
            raise ManagerError("Refusing a linked data directory")
        version = self.run("postgres", "--version", capture_output=True).stdout
        if not re.search(rb"PostgreSQL\) 17\.", version):
            raise ManagerError("PostgreSQL 17 binaries required")

    def run(self, name, *args, env=None, **kwargs):
        exe = self.bin / (name + (".exe" if os.name == "nt" else ""))
        clean = {k: v for k, v in os.environ.items() if not k.upper().startswith("PG")}
        return subprocess.run(
            [str(exe), *map(str, args)],
            env={**clean, **(env or {})},
            stdin=subprocess.DEVNULL,
            check=kwargs.pop("check", True),
            **kwargs,
        )

    def initialize(self, port, password_file, admin="bootstrap"):
        if not 1 <= port <= 65535 or type(port) is not int:
            raise ValueError("Invalid port")
        if (self.data / "PG_VERSION").exists():
            self.verify()
            return
        self.data.mkdir(mode=0o777 if os.name == "nt" else 0o700, exist_ok=True)
        self.run(
            "initdb",
            "-D",
            self.data,
            "-U",
            admin,
            "--pwfile=" + str(Path(password_file).absolute()),
            "--auth=scram-sha-256",
            "--encoding=UTF8",
            "--locale=C",
            cwd=self.home,
            stdout=subprocess.DEVNULL,
        )
        with (self.data / "postgresql.conf").open("a", encoding="utf8") as f:
            f.write(f"\nlisten_addresses='127.0.0.1'\nport={port}\nunix_socket_directories=''\n")

    def verify(self):
        if (self.data / "PG_VERSION").read_text().strip() != "17":
            raise ManagerError("Wrong cluster major version")

    def running(self):
        if not (self.data / "PG_VERSION").exists():
            return False
        self.verify()
        result = self.run("pg_ctl", "-D", self.data, "status", capture_output=True, check=False)
        if result.returncode not in (0, 3):
            raise ManagerError("pg_ctl could not inspect the cluster")
        return result.returncode == 0

    def start(self, port):
        if self.running():
            return False
        self.verify()
        free_port(port)
        self.run(
            "pg_ctl",
            "-D",
            self.data,
            "-l",
            self.home / "postgres.log",
            "-w",
            "-t",
            "60",
            "start",
            cwd=self.home,
            stdout=subprocess.DEVNULL,
        )
        return True

    def stop(self):
        if not self.running():
            return False
        self.run(
            "pg_ctl",
            "-D",
            self.data,
            "-m",
            "fast",
            "-w",
            "-t",
            "60",
            "stop",
            stdout=subprocess.DEVNULL,
        )
        return True
