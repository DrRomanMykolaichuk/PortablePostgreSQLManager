import json
import os
import socket
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from portable_pg import Manager, ManagerError, Runtime


@pytest.fixture
def db(tmp_path):
    manager = Manager(tmp_path / "test cluster")
    try:
        yield manager
    finally:
        manager.stop()


def test_lifecycle(db):
    assert db.status() == {"state": "uninitialized"}
    assert not db.stop()
    db.start()
    db.create("research")
    db.create("research")
    info = db.status()
    assert info["version"].startswith("17.") and "research" in info["databases"]
    assert "password" not in json.dumps(info)
    with db._admin() as admin:
        assert admin.execute("SHOW unix_socket_directories").fetchone() == ("",)
    with db.connect("research") as c:
        assert c.execute("SHOW listen_addresses").fetchone() == ("127.0.0.1",)
        c.execute("CREATE TABLE scores (n int)")
        c.execute("INSERT INTO scores VALUES (42)")
    assert db.stop() and not db.stop()
    assert db.status()["state"] == "stopped"
    reopened = Manager(db.home).start()
    assert reopened.status()["port"] == info["port"]
    with reopened.connect("research", "reader") as c:
        assert c.execute("SELECT n FROM scores").fetchone() == (42,)
    if os.name != "nt":
        assert not db.settings.stat().st_mode & 0o077


def test_reader_grants(db):
    db.start().create("demo")
    with db.connect("demo") as c:
        c.execute("CREATE TABLE sample (n int)")
    with db.connect("demo", "reader") as c:
        assert c.execute("SHOW transaction_read_only").fetchone() == ("on",)
        assert c.execute(
            "SELECT has_table_privilege('sample','SELECT'), has_table_privilege('sample','INSERT'), rolsuper, rolcreatedb, rolcreaterole FROM pg_roles WHERE rolname=current_user"
        ).fetchone() == (True, False, False, False, False)
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.connect("demo", "reader") as c:
        c.execute("SET TRANSACTION READ WRITE")
        c.execute("INSERT INTO sample VALUES (2)")
    with pytest.raises(ValueError):
        db.parameters("demo", "bootstrap")


def test_archive(db, tmp_path):
    db.start().create("source_db")
    with db.connect("source_db") as c:
        c.execute("CREATE TABLE events (name text)")
        c.execute("INSERT INTO events VALUES (%s)", ("Київ",))
    path = db.backup("source_db", tmp_path / "snapshot.dump")
    with pytest.raises(FileExistsError):
        db.backup("source_db", path)
    with pytest.raises(ManagerError):
        db.restore(path, "source_db")
    db.restore(path, "copy_db")
    with db.connect("copy_db", "reader") as c:
        assert c.execute("SELECT name FROM events").fetchone() == ("Київ",)


def test_isolation(db, tmp_path):
    other = Manager(tmp_path / "other")
    try:
        db.start().create("first_db")
        other.start().create("other_db")
        assert db.status()["port"] != other.status()["port"]
        assert "first_db" not in other.status()["databases"]
        assert "other_db" not in db.status()["databases"]
        assert db.stop()
        assert other.status()["state"] == "running"
    finally:
        other.stop()


def test_parallel_start(db):
    with ThreadPoolExecutor(max_workers=2) as pool:
        ports = list(pool.map(lambda _: Manager(db.home).start().status()["port"], range(2)))
    assert len(set(ports)) == 1


def test_port_busy(tmp_path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        manager = Manager(tmp_path / "occupied", port=sock.getsockname()[1])
        with pytest.raises(ManagerError, match="bind"):
            manager.start()
        assert not manager.settings.exists()


def test_refuse_existing(tmp_path):
    path = tmp_path / "old"
    path.mkdir(mode=0o700)
    (path / "db.json").write_text("original")
    with pytest.raises(ManagerError):
        Manager(path).start()
    assert (path / "db.json").read_text() == "original"


@pytest.mark.parametrize("name", ["postgres", "template0", "pg_table", "Bad Name", "ab;", "a" * 64])
def test_names(db, name):
    with pytest.raises(ValueError):
        db.parameters(name)


def test_cli(tmp_path):
    home = tmp_path / "cli"

    def invoke(*args):
        return json.loads(
            subprocess.check_output(
                [sys.executable, "-m", "portable_pg", "--home", str(home), *args], timeout=90
            )
        )

    try:
        assert invoke("start")["state"] == "running"
        assert "cli_db" in invoke("create", "cli_db")["databases"]
        assert invoke("status")["host"] == "127.0.0.1"
        assert invoke("stop")["state"] == "stopped"
    finally:
        Manager(home).stop()


def test_runtime_for_existing_application(tmp_path):
    from portable_pg.runtime import private_home

    home = tmp_path / "app"
    private_home(home)
    rt = Runtime(home)
    other = Runtime(home, bin_dir=rt.bin)
    assert other.bin == rt.bin and not other.running()
