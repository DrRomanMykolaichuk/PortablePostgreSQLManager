"""One project, one private cluster, separate owner and reader logins."""

import json
import os
import re
import secrets
import tempfile
from pathlib import Path

import psycopg
from filelock import FileLock
from psycopg import sql

from .runtime import ManagerError, Runtime, free_port, private_home


def database_name(name):
    if (
        not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", name)
        or name.startswith("pg_")
        or name in ("postgres", "template0", "template1")
    ):
        raise ValueError("Use a non-system lowercase database name")
    return name


def write_private(path, text):
    with os.fdopen(
        os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w", encoding="utf8"
    ) as out:
        out.write(text)


class Manager:
    def __init__(self, home=".portable-pg", *, port=0, bin_dir=None):
        self.home = Path(home).absolute()
        if self.home.is_symlink():
            raise ManagerError("Use a real project directory")
        self.requested = port
        self.bin_dir = bin_dir
        self.settings = self.home / "cluster.json"
        self.lock = FileLock(self.home / "manager.lock", timeout=90)

    def _load(self):
        if not self.settings.is_file() or self.settings.is_symlink():
            raise ManagerError("Run start first")
        config = json.loads(self.settings.read_text(encoding="utf8"))
        if config.get("format") != "portable-pg-1":
            raise ManagerError("Unrecognized cluster configuration")
        if self.requested and self.requested != config["port"]:
            raise ManagerError(
                "Existing cluster has a different port. Reuse it or choose a new home."
            )
        return config

    def _runtime(self):
        return Runtime(self.home, self.bin_dir)

    def _init(self, rt):
        if not self.settings.exists():
            if any(p.name != "manager.lock" for p in self.home.iterdir()):
                raise ManagerError("Refusing to adopt an existing directory. Choose an empty home.")
            config = {
                "format": "portable-pg-1",
                "port": free_port(self.requested),
                "passwords": {
                    role: secrets.token_urlsafe(32) for role in ("bootstrap", "app", "reader")
                },
            }
            write_private(self.settings, json.dumps(config, indent=2))
        cfg = self._load()
        if not (rt.data / "PG_VERSION").exists():
            # Inherit the user SID from the private home. On Windows a 0700
            # temp directory can block the restricted token used by initdb.
            with tempfile.NamedTemporaryFile(dir=self.home, delete_on_close=False) as pw:
                pw.write((cfg["passwords"]["bootstrap"] + "\n").encode())
                pw.close()
                rt.initialize(cfg["port"], pw.name)
        return cfg

    def _params(self, db, role):
        cfg = self._load()
        return {
            "host": "127.0.0.1",
            "hostaddr": "127.0.0.1",
            "port": cfg["port"],
            "dbname": db,
            "user": role,
            "password": cfg["passwords"][role],
            "sslmode": "disable",
            "connect_timeout": 5,
        }

    def _admin(self):
        c = psycopg.connect(**self._params("postgres", "bootstrap"), autocommit=True)
        actual = c.execute("SHOW data_directory").fetchone()[0]
        if Path(actual).resolve() != (self.home / "data").resolve():
            c.close()
            raise ManagerError("Connected to a different cluster")
        return c

    def start(self):
        private_home(self.home)
        with self.lock:
            rt = self._runtime()
            cfg = self._init(rt)
            rt.start(cfg["port"])
            with self._admin() as c, c.transaction():
                for role in ("app", "reader"):
                    if not c.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)).fetchone():
                        c.execute(
                            sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                                sql.Identifier(role), sql.Literal(cfg["passwords"][role])
                            )
                        )
                c.execute("ALTER ROLE reader SET default_transaction_read_only=on")
            return self

    def status(self):
        if not self.settings.exists():
            return {"state": "uninitialized"}
        cfg = self._load()
        running = self._runtime().running()
        info = {
            "state": "running" if running else "stopped",
            "host": "127.0.0.1",
            "port": cfg["port"],
        }
        if running:
            with self._admin() as c:
                info["version"] = c.execute("SHOW server_version").fetchone()[0]
                info["databases"] = [
                    r[0]
                    for r in c.execute(
                        "SELECT datname FROM pg_database WHERE NOT datistemplate ORDER BY 1"
                    )
                ]
        return info

    def stop(self):
        if not self.settings.exists():
            return False
        with self.lock:
            self._load()
            rt = self._runtime()
            if not rt.running():
                return False
            with self._admin():
                pass
            return rt.stop()

    def parameters(self, database, role="app"):
        """Private kwargs for psycopg. Do not log this dictionary."""
        if role not in ("app", "reader"):
            raise ValueError("Only app and reader are application roles")
        return self._params(database_name(database), role)

    def connect(self, database, role="app"):
        return psycopg.connect(**self.parameters(database, role))

    def _create(self, db, exclusive):
        database_name(db)
        with self._admin() as c:
            if c.execute("SELECT 1 FROM pg_database WHERE datname=%s", (db,)).fetchone():
                if exclusive:
                    raise ManagerError("Restore requires a new database name")
            else:
                c.execute(sql.SQL("CREATE DATABASE {} OWNER app").format(sql.Identifier(db)))
        with self.connect(db) as c:
            c.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
            c.execute("GRANT USAGE ON SCHEMA public TO reader")
            c.execute("GRANT SELECT ON ALL TABLES IN SCHEMA public TO reader")
            c.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO reader")

    def create(self, database):
        self._load()
        with self.lock:
            self._create(database, False)

    def _utility(self, name, db, *args):
        params = self.parameters(db)
        self._runtime().run(
            name,
            "-h",
            "127.0.0.1",
            "-p",
            params["port"],
            "-U",
            "app",
            "-w",
            "-d",
            db,
            *args,
            env={"PGPASSWORD": params["password"], "PGSSLMODE": "disable"},
        )

    def backup(self, database, path):
        self._load()
        path = Path(path)
        with self.lock:
            with self._admin():
                pass
            with tempfile.TemporaryDirectory(dir=path.parent) as d:
                tmp = Path(d) / "backup.dump"
                self._utility("pg_dump", database, "-Fc", "-f", tmp)
                tmp.chmod(0o600)
                os.link(tmp, path)
        return path

    def restore(self, path, database):
        """Only restore trusted archives. Never overwrite another database."""
        self._load()
        if not Path(path).is_file():
            raise FileNotFoundError(path)
        with self.lock:
            self._create(database, True)
            self._utility(
                "pg_restore",
                database,
                "--no-owner",
                "--no-acl",
                "--single-transaction",
                Path(path).resolve(),
            )
            self._create(database, False)
